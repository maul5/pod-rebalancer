# 인증서 운영 점검 (2026-12-21 KST)

매일 09:05 KST default/pod-rebalancer-certificates (k8s/certificates.yaml).
python -m app.certificates는 Pod 이동 없이 실행한다.
개발·운영 관리자 Pod는 루프백 전용이다. 각 TLS 볼륨의 tls.crt만 별도 경로로 투영한다.
외부 DNS 및 Ingress를 사용하지 않는다. admin.jeongsoftware.com DNS SAN과 만료일을 확인한다.
실제 프로세스의 적용 여부 및 신뢰 체인을 검증하는 것은 아니다.
인증서 개인키와 Kubernetes API 접근은 필요 없다. 기존 Telegram 발송 키만 참조한다.
SQLite 잠금을 지원하는 전용 영구 볼륨을 /state에 연결한다. 유실 시 최초 알림이 반복될 수 있다.
KST 날짜 차이 기준 30/14/7/1일 구간에 한 번씩 발송한다. 만료는 시각 기준이다.
최초 점검은 현재 구간만 발송한다. 조회 실패·복구와 지문 변경(만료 연장 시 갱신)을 구분한다.
전송 실패 시 다음 점검에 재시도한다. Telegram 수락 직후 DB 기록 전 종료 시 중복 가능하다.
기존 재배치 ALERT_ENV 기본값은 운영이다. 개발에서는 개발로 설정한다.
오프라인 테스트 명령은 python -m unittest discover -s tests 이다.

홈랩과 공개 HTTPS 점검은 별도 python -m app.public_certificates 실행으로 분리한다.
매일 09:10 KST default/pod-rebalancer-tls (k8s/public-certificates.yaml).
CHECK_CERT_MANAGER=1은 default의 ORIGINS 3건에 대한 certificates.cert-manager.io get만 필요하다.
전용 계정과 Role, RoleBinding, local-path PVC 사용. 관리자 점검과 PVC 분리.
기존 재배치 계정은 사용하지 않는다. 작업 중단 시 먼저 suspend를 설정하고 상태 PVC를 유지한다.
관리자 점검은 서비스 계정 토큰을 마운트하지 않는다.
Secret 조회 권한을 부여하지 않는다. Let's Encrypt 원본은 연속 발급 실패 기록 또는
갱신 없이 만료된 경우에만 한 번 알린다. 정상·만료 임박·조회 실패·갱신 성공·복구는 발송하지 않는다.
조회 오류는 Job 실패로 남긴다. 매일 점검 사이에 실패 후 복구되면 알림이 없을 수 있다.
CHECK_PUBLIC_TLS=1은 PUBLIC에 고정된 공개 서비스만 인증서 체인과 호스트명을 검증한다.
관리자 주소는 제외한다. 공개 HTTPS의 정상 변경과 복구는 알리지 않으며 만료 위험과 조회 오류는 별도 경고한다.
운영에서는 두 스위치 모두 활성화한다. 인증서와 DNS 설정은 변경하지 않는다.
kubectl -n default get cronjob,jobs 로 점검하고 실패 시 해당 Job 로그와 PVC 상태를 확인한다.
복구 시 신규 점검 일정만 중지하고 재배치 이미지는 직전 Git 버전의 digest로 되돌린다.

## 2026-12-21 검증 및 후속 작업

.211에서 본 저장소 Dockerfile로 빌드, Harbor manager에 게시. k3s 1.34에 맞춰
kubectl 1.35.4를 유지한다. 기반 이미지 e74c33ce는 재빌드와 복구에 필요하므로 보존한다.
단위 테스트 13건, 관리자 2건과 원본 3건 및 공개 HTTPS 9건의 점검 Job이 성공했다.
prb-test-4422e13 모의 메시지 API 수락 확인. prb-admin-k135, prb-public-k135 재점검 성공.

## 2026-12-22 정기 실행 및 빌드 점검 (KST)

01:01, 09:01 재배치 성공. 관리자 점검은 09:05:04, 원본 및 공개 HTTPS 점검은
09:10:05에 성공했다. 원본 3건 모두 갱신 실패 기록 없음.
개발 관리자 인증서는 전일과 동일한 D-30 구간, 운영은 정상이다. 동일 PVC 재사용과
단위 테스트로 중복 억제 조건을 확인했다. 수신함의 실제 메시지 수는 검증하지 않았다.

JEONG-CI ef9a0be에서 Dockerfile 및 cryptography>=42 허용 목록을 갱신했다.
.211 격리 빌드 통과 후 설치 파일 2개의 해시를 대조했다. 자동 빌드 결과는
JEONG-CI의 pod-rebalancer 프로젝트에서 해당 main 커밋의 실행 이력으로 확인한다.
