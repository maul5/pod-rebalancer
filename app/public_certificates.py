"""Read cert-manager status only; public TLS checks are opt-in and allowlisted."""
import json
import os
import ssl
import socket
import subprocess
from datetime import datetime

from cryptography import x509
from cryptography.hazmat.primitives import hashes

from app.certificates import KST
from app.notifier import deliver

ORIGINS = ("jeongsoftware-cert", "stellasoap-cert", "projectpartner-cert")
PUBLIC = ("jeongsoftware.com", "www.jeongsoftware.com", "stellasoap.co.kr",
          "www.stellasoap.co.kr", "health.stellasoap.co.kr", "projectpartner.co.kr",
          "www.projectpartner.co.kr", "projectpartner.kr", "www.projectpartner.kr")


def timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(KST)


def origin(name):
    if name not in ORIGINS:
        raise ValueError
    output = subprocess.check_output(
        ["kubectl", "-n", "default", "get", "certificate.cert-manager.io", name,
         "-o", "jsonpath={.status}"], timeout=12, stderr=subprocess.DEVNULL)
    status = json.loads(output)
    ready = next(c for c in status["conditions"] if c["type"] == "Ready")
    return dict(id=int(status["revision"]), end=status["notAfter"],
                issuance_failed=bool(status.get("lastFailureTime") or
                                     status.get("failedIssuanceAttempts", 0) > 0),
                renew=status.get("renewalTime"), ready=ready["status"] == "True")


def edge(host):
    if host not in PUBLIC:
        raise ValueError
    ctx = ssl.create_default_context()
    with socket.create_connection((host, 443), timeout=6) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            cert = x509.load_der_x509_certificate(tls.getpeercert(binary_form=True))
    return dict(id=cert.fingerprint(hashes.SHA256()).hex(),
                end=cert.not_valid_after_utc.isoformat(), ready=True)


def evaluate(name, old, current, now):
    if name in ORIGINS:
        # A valid serving certificate may remain Ready while its renewal fails.
        if current is None:
            return dict(old, failed=True), None
        end = timestamp(current["end"])
        expired = now >= end
        failure = expired or current.get("issuance_failed", False)
        state = dict(id=current["id"], end=current["end"], renewal_failed=failure)
        if not failure or (old.get("renewal_failed") and old.get("id") == current["id"]):
            return state, None
        due = "만료됨" if expired else f"D-{(end.date() - now.date()).days}"
        return state, (
            "[pod-rebalancer][인증서 갱신 실패][운영][긴급]\n"
            f"홈랩 원본 · Let's Encrypt · {name}\n"
            f"만료 {end:%Y-%m-%d %H:%M:%S} KST · {due}\n"
            "조치 · cert-manager 발급 상태와 도메인 검증 확인"
        )

    header = "[pod-rebalancer][공개 HTTPS][운영]"
    if current is None:
        return dict(old, failed=True), (None if old.get("failed") else
            f"{header}[긴급] 인증서 조회실패 · {name}\n조치 · 접근 경로와 인증서 상태 확인")
    end = timestamp(current["end"])
    days = (end.date() - now.date()).days
    band = next((n for n in (1, 7, 14, 30) if days <= n), None)
    expired = now >= end
    issue = "만료" if expired else ""
    state = dict(old, failed=False, issue=issue, band=band)
    events = []
    if issue:
        if "id" not in old:
            state.update(id=current["id"], end=current["end"])
        if issue != old.get("issue"):
            events.append(issue)
    else:
        state.update(id=current["id"], end=current["end"])
    if not expired and band and (old.get("band") != band or events):
        events.append("만료 예정")
    if not events:
        return state, None
    level = "긴급" if issue or days <= 7 else "주의" if band else "정보"
    due = "만료" if expired else f"D-{days}"
    action = "발급 및 도메인 검증 확인" if issue or band else "서비스 적용 확인"
    detail = f"만료 {end:%Y-%m-%d %H:%M:%S} KST · {due}"
    return state, f"{header}[{level}] {' / '.join(events)} · {name}\n{detail}\n조치 · {action}"


def monitor(db, send=deliver):
    targets = {}
    if os.getenv("CHECK_CERT_MANAGER") == "1":
        targets.update(dict.fromkeys(ORIGINS, origin))
    if os.getenv("CHECK_PUBLIC_TLS") == "1":
        targets.update(dict.fromkeys(PUBLIC, edge))
    db.execute("CREATE TABLE IF NOT EXISTS public_checks (name TEXT PRIMARY KEY, state TEXT)")
    ok = True
    for name, read in targets.items():
        try:
            value = read(name)
            # Validate timestamps before entering the state transaction.
            timestamp(value["end"])
            if value.get("renew"):
                timestamp(value["renew"])
        except Exception:
            value = None
            ok = False
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT state FROM public_checks WHERE name=?", (name,)).fetchone()
            state, msg = evaluate(name, json.loads(row[0]) if row else {}, value, datetime.now(KST))
            print(name, json.dumps(state, ensure_ascii=False))
            if msg and not send(msg):
                ok = False
                continue
            db.execute("INSERT OR REPLACE INTO public_checks VALUES (?, ?)", (name, json.dumps(state)))
    return ok


if __name__ == "__main__":
    import sqlite3

    with sqlite3.connect("/state/certificates.db", timeout=30) as connection:
        raise SystemExit(0 if monitor(connection) else 1)
