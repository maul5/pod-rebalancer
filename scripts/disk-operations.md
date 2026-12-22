
## PRB-DISK-1797782093 · 2026-12-21 KST · JEONG-DEV-01

대표 승인 범위는 .211/.212 재생성 가능한 캐시와 오래된 임시 파일 정리 및 정기 보고다.
.211 jt 사용자 crontab은 UTC 07:59, 15:59, 23:59에 /home/jt/pod-rebalancer/scripts/disk_snapshot.py를
flock으로 실행한다. uv cache prune --offline 및 30일간 수정·접근 없는 jt pip HTTP 캐시만 처리한다.
.212는 별도 cron으로 apt 캐시를 정리한다. .211은 /run/jeong-ci-harbor/capacity.json의 150초 이내 Harbor 저장소 수치만 사용한다.
.212 정리 성공 여부는 해당 서버 로그에서 별도 확인한다. harbor-operations.md 참조.
기존 disk_snapshot.py는 이미지·볼륨·로그·운영 데이터를 정리하지 않는다. .211의 별도 Docker 작업은 아래 항목을 참조한다. 여유 변동은 다른 프로세스의 영향도 포함한다.
default/pod-rebalancer-disk ConfigMap을 기존 CronJob이 KST 01:01, 09:01, 17:01에 읽는다.
15분 초과 시 확인 불가, 여유 20% 미만 주의, 10% 미만 위험. 수동 Job은 실제 Pod를 이동하므로 점검용으로 실행하지 않는다.
crontab -l, journalctl -t pod-rebalancer-disk -n 10, kubectl -n default get cm pod-rebalancer-disk -o yaml 로
시각과 cleanup=done을 확인한다. 장애 시 cron PATH와 jt의 kubectl 권한을 확인한다.
승인된 복구 시 해당 cron 행만 해제하고 DISK_SNAPSHOT 참조 제거 및 직전 이미지로 복구한다.
직전 이미지 harbor.local/manager/pod-rebalancer@sha256:4267e7259545fca10a6cb88c8735143157134ea41464fabeb5867f8315b3be64
알림 이미지 harbor.local/manager/pod-rebalancer@sha256:e74c33ce06603a3e5e50b2d27af2ee640d4826300e82dd1460ceb6b065054d43


## PRB-DISK · .211 Docker 자동 정리 · 2026-12-21 KST

대표 지시로 Pod Rebalancer의 .211 호스트 작업에 Docker 이미지 정리를 추가했다. jt 사용자 cron에서 매시간 45분에 scripts/docker_cleanup.py --apply를 실행한다. 기존 disk_snapshot.py와 disk.lock을 공유하며 매일 세 번 보내는 용량 보고는 그대로 유지한다. JEONG-CI는 기존 용량 감시와 경고를 유지한다.

- .211 로컬 Docker 소켓과 데이터 경로를 확인하고 루트 파일시스템 사용률(사용량 / (사용량 + 일반 사용자 여유))이 70% 이상일 때만 처리한다. 30분 이상 지난 dangling 이미지 중 컨테이너가 참조하지 않는 대상만 Docker image prune으로 정리한다. 태그와 저장소 digest를 검사한다. 정상 및 중지 컨테이너, 볼륨, Harbor와 k3s에는 삭제 명령을 실행하지 않는다.
- 실행 중인 CI나 Docker 명령을 감지하거나 정리 후보가 바뀌면 17초 간격으로 최대 세 번 재확인한다. 계속 busy 또는 deferred면 다음 시간에 다시 확인한다. 용량 변동에는 다른 작업의 영향이 포함된다.
- 확인 명령은 cd ~/pod-rebalancer 후 /usr/bin/python3 -B scripts/docker_cleanup.py 이다. --apply 없이는 삭제하지 않는다. journalctl -t pod-rebalancer-docker -n 10으로 상태와 제거 수, 정리 전후 바이트를 확인한다. 오류 시 Docker 권한과 cron 실행 계정 및 사용자 systemd 상태를 확인한다.
- 중지하려면 crontab -e에서 docker_cleanup.py가 포함된 한 줄만 해제한다. 기존 디스크 보고용 행은 보존한다. 설치 전 백업은 ~/pod-rebalancer/crontab.before-docker-20261221이다. 삭제된 빌드 중간 이미지는 필요 시 재빌드한다. 운영 CronJob을 수동 실행하면 Pod가 재배치될 수 있으므로 이 작업 검증에는 사용하지 않는다.

### PRB-DISK-DEV · 2026-12-23 KST

대표 승인으로 .211 기존 매시 45분 작업에 로컬 개발 이미지 정리를 추가했다.
사용률 70% 이상에서만 실행하며 기존 무태그 정리와 같은 잠금을 사용한다.
Harbor의 projectpartner, jeongsoftware-homepage, health, jeong-starter 프로젝트에 한해
저장소별 최신 dev- 이미지 3개와 경계 시각 동률을 보존하고 생성 24시간 이상인 후보를 회차별 최대 12개 검사한다.
동일 태그의 원격 digest, 단일 로컬 태그와 digest, 이미지 ID, 실행·중지 컨테이너 참조 여부를 확인한다.
불일치·조회 실패는 보존한다. 강제 삭제 없이 로컬 태그만 제거하며 원격 삭제 및 빌드 캐시 정리는 하지 않는다.
dev_candidates, dev_verified, dev_removed, dev_unverified, dev_deferred를 기존 로그에서 확인한다.
복구는 승인 후 disk.lock을 잡고 배포 전 백업으로 스크립트를 교체한다. 원격 이미지 복원은 digest로 pull한다.
