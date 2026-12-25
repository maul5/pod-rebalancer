# 인증서 상태 관리 · STD-001 v1.17

내부 관리자(admin, checks.env)와 공개 인증서(public, public_checks.name)는 별도 SQLite 볼륨을 사용한다.
각 행은 한 대상의 마지막 알림 상태다. SQL 6개는 0da1337 버전의 경로와 내용을 보존한다.

1. backend/{admin,public}/ddl/V001은 각 대상의 초기 테이블 정의다. 운영에서는
   메모리에만 실행해 기존 DB 구조를 대조한다. 누락·불일치 시 자동 생성하지 않는다.
2. backend/{admin,public}/dml/V002는 초기 데이터 전용이다. 필요 시 승인한 대상의
   :env 또는 :name에 빈 상태를 0~1행 추가하며 기존 행을 덮어쓰지 않는다.
3. test/seed/{admin,public}/V001은 빈 격리 DB에 구조 V001 적용 후 실행한다.
   가상 데이터 2행을 추가한다. 반복 실행은 중복을 만들지 않는다.

일반 조회와 상태 저장은 Python에 유지한다. 이미지에는 DDL 두 개만 포함한다.
적용한 파일은 변경하지 않고 업무별 다음 버전을 부여한다. 배포 전에 GitHub 게시본,
대상과 백업을 확인한다. 운영 DB 접근 및 변경은 별도 승인 대상이다.
실패 시 트랜잭션을 롤백하고, 커밋 후에는 승인받은 백업 복구 절차를 따른다.
검증: python -B -m unittest discover -s tests -p test_sql.py
