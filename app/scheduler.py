from __future__ import annotations

"""기존 호출 코드를 위해 재배치 서비스의 이전 모듈 경로를 유지한다."""

from app.adapters.kube_api import KubeApiGateway
from app.adapters.kubectl_metrics import KubectlMetricsGateway
from app.services.rebalancer import RebalanceService


def run_rebalancer():
    """기존 호출 방식으로 재배치 서비스를 실행한다."""

    return RebalanceService(KubectlMetricsGateway(), KubeApiGateway()).run()
