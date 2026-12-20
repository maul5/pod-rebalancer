# Harbor .212 · PRB-DISK-1797782093 · 2026-12-21 KST

JEONG-DEV-01 / jt 인계. 대표 승인 범위는 재생성 가능한 캐시 정리와 점검이다.
UTC 서버 cron /etc/cron.d/pod-rebalancer-apt 에서 root 권한으로
/usr/local/sbin/pod-rebalancer-apt 를 매일 한국 시간 00:59, 08:59, 16:59 실행한다.
apt-get autoclean으로 더 이상 다운로드할 수 없는 패키지 캐시만 정리한다.
Harbor 이미지, 볼륨, DB, 로그는 제외한다. 수동 실행은 승인 범위에서만 한다.
sudo journalctl -t pod-rebalancer-apt -n 10 에서 cleanup=done 확인.
오류 시 cron 상태와 apt 잠금을 확인한다. 복구 시 승인 후 전용 cron 파일만 비활성화한다.
Telegram에는 .211이 수집한 Harbor 용량만 보낸다. 정리 결과는 이 서버 로그에서 확인한다.
