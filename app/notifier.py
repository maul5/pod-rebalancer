from __future__ import annotations

import json
import os
import time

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
