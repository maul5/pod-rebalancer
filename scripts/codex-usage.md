# Codex 사용량과 디스크 보고

개발 PC에서 로그인한 사용자로 PodRebalancer-CodexUsage 예약 작업이 매일
00:55, 08:55, 16:55 KST에 실행된다. Codex app-server의 account/rateLimits/read만
호출한다. 모델 요청, 유료 구매, 초기화 사용은 하지 않는다.

default/pod-rebalancer-codex ConfigMap의 CODEX_SNAPSHOT에 측정 시각,
한도 구간(분), 사용률, 다음 초기화 시각과 제공되는 경우 무료 초기화 가능 횟수만
기록한다. 계정 식별자와 인증 자료는 기록하지 않는다. 계정 전체 한도이며 토큰 수가 아니다.
재배치 CronJob은 01:01, 09:01, 17:01 기존 디스크 보고에 포함한다.
잔여 20% 미만은 주의이며, 30분 경과 또는 초기화 시각이 지난 값은 조회 불가다.

PC가 꺼져 있거나 로그아웃, 절전, Codex 로그인 만료, 클러스터 연결 실패 시
기존 작업에는 영향이 없다. 작업 스케줄러의 마지막 결과와 다음 실행 시각을 확인한다.
설치 시 기본 kubeconfig의 default 컨텍스트와 운영 주소, Windows KST 설정을 확인한다.
ConfigMap이 없을 때만 kubectl -n default create configmap pod-rebalancer-codex 실행.
개발 PC에서 scripts/install_usage.ps1로 사용자 전용 복사본과 일정을 등록한다.
Python 또는 kubectl 경로 변경 시 재등록한다. Start-ScheduledTask -TaskName PodRebalancer-CodexUsage 로
데이터만 갱신할 수 있다. 운영 재배치 Job은 테스트로 실행하지 않는다.
중단 시 해당 Windows 작업만 비활성화한다. 알림 원복 시 이전 k8s/cronjob.yaml을 사용한다.
