"""kubectl로 노드 사용량을 조회한다.

CLI 실행과 출력 해석을 분리해 재배치 정책이 출력 형식에 의존하지 않도록 한다."""

from __future__ import annotations

import subprocess
import time

from app.config import settings
from app.domain.models import NodeMetric


class KubectlError(RuntimeError):
    """kubectl로 메트릭을 조회하는 도중 처리를 계속할 수 없을 때 발생한다."""



def _run_kubectl(args: list[str]) -> str:
    """kubectl 명령을 실행하고 표준 출력을 문자열로 반환한다."""

    command = [settings.kubectl_bin, *args]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise KubectlError(completed.stderr.strip() or f"kubectl command failed: {' '.join(command)}")
    return completed.stdout



def _parse_percent(raw: str) -> int | None:
    """사용률을 숫자로 변환한다. 측정값이 없으면 None을 반환한다."""

    value = raw.rstrip('%')
    if value == '<unknown>':
        return None
    return int(value)


class KubectlMetricsGateway:
    """kubectl top nodes 출력에서 노드별 CPU와 메모리 사용률을 수집한다."""

    def get_node_metrics(self) -> list[NodeMetric]:
        """Metrics API의 일시적인 응답 누락에 대비해 조회를 재시도한다."""

        last_error: KubectlError | None = None
        for attempt in range(settings.metrics_retry_count):
            try:
                output = _run_kubectl(['top', 'nodes', '--no-headers'])
                break
            except KubectlError as error:
                last_error = error
                if 'Metrics API not available' not in str(error):
                    raise
                if attempt == settings.metrics_retry_count - 1:
                    raise
                time.sleep(settings.metrics_retry_delay_seconds)
        else:
            if last_error is not None:
                raise last_error
            raise KubectlError('Unable to load node metrics.')

        metrics: list[NodeMetric] = []
        for line in output.splitlines():
            columns = line.split()
            if len(columns) < 5:
                continue

            # 클러스터 복구 중 <unknown>이 나타나면 해당 행만 건너뛴다.
            cpu_percent = _parse_percent(columns[2])
            memory_percent = _parse_percent(columns[4])
            if cpu_percent is None or memory_percent is None:
                print(f'metrics warning: skipped node line with unknown values: {line}')
                continue

            metrics.append(
                NodeMetric(
                    name=columns[0],
                    cpu_percent=cpu_percent,
                    memory_percent=memory_percent,
                )
            )
        return metrics
