# pod-rebalancer

[인증서 상태 DB 관리 기준 및 적용 순서](db/README.md)

Kubernetes(k3s) 환경에서 노드의 CPU와 메모리 사용률을 기준으로 Pod를 순차 재배치해 클러스터의 자원 균형을 유지합니다.

## 주요 기능과 동작 방식

1. `kubectl top nodes`로 사용률을 조회하고 `(100 - CPU%) + (100 - Memory%)`로 점수를 계산합니다.
2. 점수가 낮은 노드부터 확인해 이동 후보가 있는 첫 노드를 선택합니다. 기본 대상은 `default` 네임스페이스에서 복제본이 2개 이상인 Deployment의 Pod입니다.
3. 대상 노드를 `cordon`하고 직전 실행에서 이동한 Deployment와 같은 실행에서 연속 이동하는 Deployment는 건너뜁니다.
4. 기존 Pod 이름을 기록한 뒤 하나씩 삭제합니다. 새 Pod의 배치는 Kubernetes 스케줄러가 결정합니다.
5. 새 Pod가 Ready 상태가 될 때까지 기본 60초간 기다립니다. 시간이 초과되면 해당 후보를 건너뛰고 다음 후보를 확인합니다.
6. 기본 이동 한도는 `MAX_MOVE = max(1, min(2, node_count // 3))`입니다.
7. 노드를 `uncordon`하고 이동한 Deployment 목록을 ConfigMap에 저장합니다. 실행 결과는 JSON 로그와 텔레그램으로 전달합니다.

## 프로젝트 구조

```text
pod-rebalancer/
├── app/
│   ├── adapters/
│   │   ├── kube_api.py
│   │   └── kubectl_metrics.py
│   ├── domain/models.py
│   ├── services/rebalancer.py
│   ├── certificates.py
│   ├── public_certificates.py
│   ├── config.py
│   ├── k8s.py
│   ├── main.py
│   ├── notifier.py
│   └── scheduler.py
├── k8s/
│   ├── configmap.yaml
│   ├── cronjob.yaml
│   ├── rbac.yaml
│   └── secret.example.yaml
├── scripts/
│   ├── deploy_to_k3s.py
│   └── push_to_harbor.py
├── tests/
├── Dockerfile
├── requirements.txt
└── README.md
```

## 모듈별 역할

- `app/adapters/kubectl_metrics.py`: kubectl 실행과 노드 사용량 출력 해석을 담당합니다.
- `app/adapters/kube_api.py`: Kubernetes Python 클라이언트로 리소스 조회, 노드 제어, Pod 삭제, 교체 Pod 확인과 ConfigMap 상태 저장을 처리합니다.
- `app/services/rebalancer.py`: 노드 선택, 이동 한도와 제외 조건을 결정합니다.
- `app/domain/models.py`: 노드 지표, 이동 후보, 개별 처리 결과와 전체 실행 결과를 정의합니다.
- `app/main.py`와 `app/notifier.py`: 실행 흐름과 텔레그램 알림을 각각 담당합니다.
- `app/k8s.py`와 `app/scheduler.py`: 기존 모듈 경로를 사용하는 코드와 호환성을 유지합니다.

## 실행 일정

한국 시간(Asia/Seoul) 기준입니다.

- 01:01, 09:01, 17:01: Pod 재배치와 [디스크 보고](scripts/disk-operations.md)
- 09:05, 09:10: [내부 관리자 및 공개 인증서 점검](scripts/certificates.md)

## Kubernetes 배포

승인된 환경에서 재배치 작업에 필요한 리소스를 적용합니다.

```bash
kubectl apply -f k8s/rbac.yaml
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/cronjob.yaml
```

## Harbor 이미지와 원격 배포

- `scripts/push_to_harbor.py`: SSH로 빌드 서버에 접속해 Docker 이미지를 빌드하고 Harbor에 게시합니다. 기본 태그는 `harbor.local/manager/pod-rebalancer:latest`이며 운영 CronJob은 검증된 digest를 사용합니다.
- `scripts/deploy_to_k3s.py`: SSH로 원격 서버에서 Kubernetes 리소스를 적용합니다.
