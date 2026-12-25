"""Daily observation only. Connect by private IPv4, use the domain only for SNI."""
import ipaddress
import json
import os
import socket
import sqlite3
import ssl
from pathlib import Path
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes

from app.notifier import deliver
from app.schema import check_schema

DOMAIN = "admin.jeongsoftware.com"
KST = timezone(timedelta(hours=9))
NETWORKS = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def endpoint(value):
    host, port = value.split(":")
    ip = ipaddress.IPv4Address(host)
    if not any(ip in net for net in NETWORKS) or not 1 <= int(port) <= 65535:
        raise ValueError
    return str(ip), int(port)


def observe(address):
    if address in ("dev", "prod"):
        pem = Path("/certs", address, "tls.crt").read_bytes()
        return details(x509.load_pem_x509_certificate(pem))
    # Expired and privately issued leaves must remain observable. No HTTP or credentials.
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with socket.socket(socket.AF_INET) as sock:
        sock.settimeout(6)
        sock.connect(address)
        with ctx.wrap_socket(sock, server_hostname=DOMAIN) as tls:
            cert = x509.load_der_x509_certificate(tls.getpeercert(binary_form=True))
    return details(cert)


def details(cert):
    names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    if DOMAIN not in [v.lower() for v in names.get_values_for_type(x509.DNSName)]:
        raise ValueError
    return cert.fingerprint(hashes.SHA256()).hex(), cert.not_valid_after_utc.astimezone(KST)


def decide(env, previous, leaf, now):
    state = dict(previous)
    if leaf is None:
        state["failed"] = True
        if previous.get("failed"):
            return state, None
        kind, level, detail, action = "인증서 조회실패", "긴급", "만료 확인 불가", "내부 주소·포트·SAN 확인"
    else:
        fingerprint, expiry = leaf
        days = (expiry.date() - now.date()).days
        band = "만료" if expiry <= now else next(
            (f"D-{n}" for n in (1, 7, 14, 30) if days <= n), "정상")
        state = dict(id=fingerprint, expiry=expiry.timestamp(), band=band)
        events = []
        if previous.get("id") and previous["id"] != fingerprint:
            events.append("갱신" if expiry.timestamp() > previous["expiry"] else "교체")
        if previous.get("failed"):
            events.append("조회복구")
        if band != "정상" and (events or band != previous.get("band")):
            events.append("만료" if band == "만료" else "만료 예정")
        if not events:
            return state, None
        kind = "인증서 " + " / ".join(events)
        level = "긴급" if days <= 7 else "주의" if days <= 30 else "정보"
        remaining = "만료" if expiry <= now else f"D-{days}"
        detail = f"만료 {expiry:%Y-%m-%d %H:%M:%S} KST · {remaining}"
        action = "즉시 갱신 및 적용 확인" if days <= 7 else "갱신 일정 확인" if days <= 30 else "내부 접속 확인"
    return state, (f"[pod-rebalancer][{kind}][{env}][{level}] 정소프트웨어 관리자\n"
                   f"{DOMAIN}\n{detail}\n조치 · {action}")


def run(db, targets, read=observe, send=deliver, clock=lambda: datetime.now(KST)):
    check_schema(db, "admin")
    ok = True
    for env, value in targets.items():
        try:
            if not value or list(targets.values()).count(value) != 1:
                raise ValueError
            leaf = read(value if value in ("dev", "prod") else endpoint(value))
        except Exception:
            leaf = None
            ok = False
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state FROM checks WHERE env=?", (env,)).fetchone()
            state, message = decide(env, json.loads(row[0]) if row else {}, leaf, clock())
            print(env, state.get("band") if leaf else "조회실패")
            if message and not send(message):
                print(env, "알림 실패")
                ok = False
                continue
            db.execute("INSERT OR REPLACE INTO checks VALUES (?, ?)", (env, json.dumps(state)))
    return ok


if __name__ == "__main__":
    targets = {"개발": os.getenv("ADMIN_DEV_TLS", "dev"), "운영": os.getenv("ADMIN_PROD_TLS", "prod")}
    with sqlite3.connect("file:/state/certificates.db?mode=rw", uri=True, timeout=30) as db:
        raise SystemExit(0 if run(db, targets) else 1)
