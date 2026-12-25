# 인증서 상태 관리 · STD-001 v1.17

내부 관리자(admin, checks.env)와 공개 인증서(public, public_checks.name)는 별도 SQLite 볼륨을 사용한다.
각 행은 한 대상의 마지막 알림 상태다. DDL 2개와 가상 데이터 SQL 2개는 0da1337의 내용을 보존한다.

1. backend/{admin,public}/ddl/V001은 각 대상의 초기 테이블 정의다. 운영에서는
   메모리에만 실행해 기존 DB 구조를 대조한다. 누락·불일치 시 자동 생성하지 않는다.
2. test/seed/{admin,public}/V001은 빈 격리 DB에 구조 V001 적용 후 실행한다.
   가상 데이터 2행을 추가한다. 반복 실행은 중복을 만들지 않는다.

일반 조회와 상태 저장은 Python에 유지한다. 이미지에는 DDL 두 개만 포함한다.
적용한 파일은 변경하지 않고 업무별 다음 버전을 부여한다. 배포 전에 GitHub 게시본,
대상과 백업을 확인한다. 운영 DB 접근 및 변경은 별도 승인 대상이다.
실패 시 트랜잭션을 롤백하고, 커밋 후에는 승인받은 백업 복구 절차를 따른다.
검증: python -B -m unittest discover -s tests -p test_sql.py

## V002 폐기 기록

최초 점검 시 Python이 상태를 저장하므로 별도 초기 행은 필요하지 않다.
6763777의 적용 기록상 개발·운영 DB 미실행이며, f089ba3에서 격리 테스트만 참조했다.
기존 DB의 행은 변경하지 않는다. V002 번호는 재사용하지 않는다.
7efa13a, 0da1337, 6763777, f089ba3의 Git 원본을 대조한 SHA-256:

- admin: `feb7eb8b21e422f443cd36ff186f5936e832e1cbe7abe72f408dbee881535656`
- public: `df0c614a3b3750bd26ca405d9fd586b13f8232fbfed8486e0d55d49591d6c412`
