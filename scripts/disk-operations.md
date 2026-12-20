
## PRB-DISK-1797782093 · 2026-12-21 KST · JEONG-DEV-01

대표 승인 범위는 .211/.212 재생성 가능한 캐시와 오래된 임시 파일 정리 및 정기 보고다.
.211 jt 사용자 crontab은 UTC 07:59, 15:59, 23:59에 /home/jt/pod-rebalancer/scripts/disk_snapshot.py를
flock으로 실행한다. uv cache prune --offline 및 30일간 수정·접근 없는 jt pip HTTP 캐시만 처리한다.
.212는 별도 cron으로 apt 캐시를 정리한다. .211은 /run/jeong-ci-harbor/capacity.json의 150초 이내 Harbor 저장소 수치만 사용한다.
.212 정리 성공 여부는 해당 서버 로그에서 별도 확인한다. harbor-operations.md 참조.
이미지·볼륨·로그·운영 데이터는 정리하지 않는다. 여유 변동은 다른 프로세스의 영향도 포함한다.
default/pod-rebalancer-disk ConfigMap을 기존 CronJob이 KST 01:01, 09:01, 17:01에 읽는다.
15분 초과 시 확인 불가, 여유 20% 미만 주의, 10% 미만 위험. 수동 Job은 실제 Pod를 이동하므로 점검용으로 실행하지 않는다.
crontab -l, journalctl -t pod-rebalancer-disk -n 10, kubectl -n default get cm pod-rebalancer-disk -o yaml 로
시각과 cleanup=done을 확인한다. 장애 시 cron PATH와 jt의 kubectl 권한을 확인한다.
승인된 복구 시 해당 cron 행만 해제하고 DISK_SNAPSHOT 참조 제거 및 직전 이미지로 복구한다.
직전 이미지 harbor.local/manager/pod-rebalancer@sha256:4267e7259545fca10a6cb88c8735143157134ea41464fabeb5867f8315b3be64
알림 이미지 harbor.local/manager/pod-rebalancer@sha256:e74c33ce06603a3e5e50b2d27af2ee640d4826300e82dd1460ceb6b065054d43
