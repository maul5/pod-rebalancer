"""어댑터, 재배치 서비스, 알림 코드가 공유하는 데이터 모델이다.

Kubernetes 클라이언트 객체 대신 정책 판단과 결과 보고에 필요한 값만 담는다."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NodeMetric:
    """재배치 정책에서 사용하는 노드별 CPU와 메모리 사용률이다."""

    name: str
    cpu_percent: int
    memory_percent: int

    @property
    def score(self) -> int:
        """점수가 낮을수록 노드가 바쁘고 남은 자원이 적다."""
        return (100 - self.cpu_percent) + (100 - self.memory_percent)


@dataclass(frozen=True)
class PodCandidate:
    """부하가 높은 노드에서 이동 후보로 선택한 Deployment 소속 Pod다."""

    pod_name: str
    deployment_name: str
    node_name: str
    replicas: int


@dataclass(frozen=True)
class MoveResult:
    """재배치 후보 Pod 한 개의 처리 결과다."""

    pod_name: str
    deployment_name: str
    status: str
    message: str


@dataclass(frozen=True)
class RebalanceResult:
    """CronJob 한 번의 실행에서 이동하거나 건너뛴 Pod를 집계한다."""

    worst_node: str
    max_move: int
    moved: list[MoveResult]
    skipped: list[MoveResult]
