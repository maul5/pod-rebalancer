from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone

import requests
from requests import RequestException

from app.config import settings
from app.domain.models import RebalanceResult


def disk_lines():
    try:
        data = json.loads(os.getenv("DISK_SNAPSHOT", "{}"))
        if not 0 <= time.time() - data["stamp"] <= 900:
            data = {}
    except (ValueError, KeyError, TypeError):
        data = {}
    for key, label in (("build", ".211 /"), ("harbor", ".212 Harbor")):
        try:
            free, total = data[key]
            if not 0 <= free <= total or total <= 0:
                raise ValueError
            ratio = free / total
            level = "위험" if ratio < 0.1 else "주의" if ratio < 0.2 else "정상"
            detail = "용량 조회만"
            if key == "build":
                detail = "캐시 정리 미완료"
                if data.get("cleanup") == "done":
                    detail = f"캐시 정리 완료, 여유 변동 {data['delta'] / 2**20:+.1f} MiB"
            yield f"{label} {level} · 여유 {free / 2**30:.1f}/{total / 2**30:.1f} GiB ({ratio:.1%}) · {detail}"
        except (ValueError, TypeError, KeyError, OverflowError):
            yield f"{label} 확인 불가"


def codex_lines():
    kst = timezone(timedelta(hours=9))
    now = time.time()
    try:
        data = json.loads(os.environ["CODEX_SNAPSHOT"])
        stamp = data["stamp"]
        if type(stamp) is not int or not 0 <= now - stamp <= 1800:
            raise ValueError
        windows = data["windows"]
        if not isinstance(windows, list) or not 1 <= len(windows) <= 2:
            raise ValueError
        lines = [f"[Codex 사용량] {datetime.fromtimestamp(stamp, kst):%m/%d %H:%M} KST 기준"]
        for minutes, used, reset in windows:
            if (type(minutes) is not int or not 0 < minutes <= 525600 or
                    type(used) not in (int, float) or not 0 <= used <= 100 or
                    type(reset) is not int or not now < reset <= stamp + minutes * 60 + 300):
                raise ValueError
            label = {10080: "주간", 300: "5시간"}.get(minutes, f"{minutes}분")
            level = " · 주의" if used > 80 else ""
            lines.append(f"{label} 사용 {used:g}% · 잔여 {100-used:g}%{level}")
            lines.append(f"초기화 예정 {datetime.fromtimestamp(reset, kst):%m/%d %H:%M} KST")
        count = data.get("credits")
        if type(count) is int and 0 <= count <= 1000:
            lines.append(f"무료 초기화 {count}회 보유")
        return lines
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError, OSError):
        return ["[Codex 사용량] 조회 불가 · 개발 PC 수집 상태 확인"]


def rebalance_message(result: RebalanceResult, failed=False) -> str:
    timeout = any(item.status == "timeout" for item in result.skipped)
    level = "긴급" if failed else "주의" if timeout else "정보"
    kind = "재배치 장애" if failed else "Pod 재배치"
    action = "Job 로그와 노드 cordon 상태 확인" if failed else (
        "교체 Pod Ready 확인" if timeout else "추가 조치 없음")
    environment = os.getenv("ALERT_ENV", "운영")
    moved_lines = [f"- {item.pod_name} ({item.deployment_name}): {item.message}" for item in result.moved] or ['- none']
    skipped_lines = [f"- {item.pod_name} ({item.deployment_name}): {item.message}" for item in result.skipped] or ['- none']
    message = '\n'.join(
        [
            f'[pod-rebalancer][{kind}][{environment}][{level}]',
            f'대상 {settings.namespace} / {result.worst_node or "노드 미확정"} · {action}',
            f'namespace: {settings.namespace}',
            f'worst node: {result.worst_node or "n/a"}',
            f'max move: {result.max_move}',
            'moved:',
            *moved_lines,
            'skipped:',
            *skipped_lines,
            f"[pod-rebalancer][디스크 점검][{environment}] 여유 20% 미만 시 점검",
            *disk_lines(),
            *codex_lines(),
        ]
    )

    return message


def send_telegram(result: RebalanceResult, failed=False) -> None:
    deliver(rebalance_message(result, failed))


def deliver(message: str) -> bool:
    if not settings.telegram_bot_token or not settings.telegram_chat_id:
        return False
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
            json={'chat_id': settings.telegram_chat_id, 'text': message},
            timeout=10,
        )
        response.raise_for_status()
        return response.json().get("ok") is True
    except (RequestException, ValueError, AttributeError) as error:
        print(f'telegram warning: {type(error).__name__}')
        return False
