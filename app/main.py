"""재배치 작업의 진입점이다.

어댑터와 서비스를 구성하고 한 번 실행한 뒤 결과를 JSON 로그와 텔레그램으로 전달한다."""

from __future__ import annotations

import json
import sys

from app.adapters.kube_api import KubeApiGateway
from app.adapters.kubectl_metrics import KubectlError, KubectlMetricsGateway
from app.domain.models import RebalanceResult
from app.notifier import send_telegram
from app.services.rebalancer import RebalanceService


def _print_result(result: RebalanceResult) -> None:
    """kubectl logs에서 처리 결과를 확인할 수 있도록 JSON을 출력한다."""

    payload = {
        'worst_node': result.worst_node,
        'max_move': result.max_move,
        'moved': [
            {
                'pod_name': item.pod_name,
                'deployment_name': item.deployment_name,
                'status': item.status,
                'message': item.message,
            }
            for item in result.moved
        ],
        'skipped': [
            {
                'pod_name': item.pod_name,
                'deployment_name': item.deployment_name,
                'status': item.status,
                'message': item.message,
            }
            for item in result.skipped
        ],
    }
    print(json.dumps(payload, ensure_ascii=False))


def main() -> int:
    """재배치를 한 번 실행하고 성공 여부에 따라 종료 코드를 반환한다."""

    result = RebalanceResult(worst_node='', max_move=0, moved=[], skipped=[])

    # 서비스가 구체적인 구현에 의존하지 않도록 여기서 어댑터를 연결한다.
    try:
        service = RebalanceService(KubectlMetricsGateway(), KubeApiGateway())
        result = service.run()
        _print_result(result)
        send_telegram(result)
        return 0
    except KubectlError as error:
        print(f'kubectl error: {error}', file=sys.stderr)
        send_telegram(result, failed=True)
        return 1
    except Exception as error:  # pragma: no cover
        print(f'unexpected error: {error}', file=sys.stderr)
        send_telegram(result, failed=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
