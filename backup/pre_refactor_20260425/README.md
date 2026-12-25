# 리팩터링 전 백업

이 디렉터리는 모듈 분리 이전의 소스와 문서를 보관합니다.

- 백업 기준 커밋: 3408b8a14b8a252fb99b87d048ca3b5b0b08748e
- 리팩터링 커밋: 16191aa11904cd2d15f9de96fd2a56feb6de082d
- 백업 일자: 2026-04-25

## 백업 파일

- README.md
- app/k8s.py
- app/main.py
- app/notifier.py
- app/scheduler.py

## 복구 시 유의 사항

1. 복구 전에 현재 변경 사항을 보존하고 기준 커밋과 백업 파일을 대조합니다.
2. 리팩터링으로 추가된 `app/adapters/`, `app/domain/`, `app/services/`의 의존 관계를 확인합니다.
3. 복구 후 모듈 경로와 실행 진입점을 검증합니다. 이 백업에는 이후의 기능 변경이 포함되지 않습니다.
