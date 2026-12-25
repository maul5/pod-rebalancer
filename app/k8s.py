from __future__ import annotations

"""기존 코드가 같은 경로에서 Kubernetes 기능을 가져올 수 있도록 호환성을 유지한다.

리소스 제어는 kube_api가, 노드 사용량 조회는 kubectl_metrics가 담당한다."""

from app.adapters.kube_api import KubeApiGateway
from app.adapters.kubectl_metrics import KubectlError, KubectlMetricsGateway
from app.domain.models import NodeMetric, PodCandidate

__all__ = [
    'KubeApiGateway',
    'KubectlError',
    'KubectlMetricsGateway',
    'NodeMetric',
    'PodCandidate',
]
