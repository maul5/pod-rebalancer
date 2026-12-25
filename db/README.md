# 인증서 알림 상태 SQL

SQLite DB 두 개는 파일명이 같아도 별도 볼륨이다. 각 경로의 버전은 독립적이다.

| 대상 | 구조 및 초기화 | 가상 데이터 | 한 행의 의미 |
|---|---|---|---|
| 내부 관리자 | [DDL](backend/admin/ddl/) · [DML](backend/admin/dml/) | [admin](test/seed/admin/) | checks.env 환경별 마지막 알림 상태 |
| 공개 HTTPS 및 원본 | [DDL](backend/public/ddl/) · [DML](backend/public/dml/) | [public](test/seed/public/) | public_checks.name 도메인 또는 인증서 이름별 마지막 상태 |

## 적용 순서와 영향

1. 적용 전 GitHub 커밋, SQL 버전, 환경과 대상 볼륨, 기존 스키마와 백업을 확인한다.
   운영 DB 접근과 적용은 건별 승인 대상이다. 이 디렉터리를 일괄 실행하지 않는다.
2. backend/<업무>/ddl의 V001은 현행 구조를 기록한 기준 DDL이다. 빈 DB에 테이블 하나를 만들고
   데이터는 추가하지 않는다. 기존 테이블의 구조를 교정하지 않으므로 불일치하면 중단한다.
3. V002는 선택 사항이다. 누락된 단일 키의 빈 JSON 상태만 초기화한다.
   SQLite 바인딩으로 admin은 :env, public은 :name을 제공한다. 기존 키는 변경하지 않는다.
   영향은 0~1행이다. 최초 관찰과 동일하게 처리하며 과거 발송 이력을 복원하지 않는다.
4. test/seed의 V001은 빈 테스트 DB에 구조 V001 적용 후에만 사용한다.
   대상별 가상 상태 2행을 추가하고 재실행 시 기존 키는 건너뛴다. 운영 이미지에 포함하지 않는다.
5. 트랜잭션에서 행 수, 기본 키, JSON과 무결성을 검증한 뒤 커밋한다. 실패 시 롤백한다.
   커밋 이후 복구는 별도 승인 후 해당 DB의 일관된 백업으로 수행한다.

## 변경 관리

업무별 ddl과 dml은 하나의 버전 순서를 공유한다. 적용된 SQL은 수정하지 않고 다음 V번호와 변경 이유를 추가한다.
가상 데이터는 별도 버전으로 관리한다. 별도 복구 SQL은 없으며 트랜잭션과 백업 복원을 사용한다.
실제 데이터, 덤프, 계정, 연결 정보는 넣지 않는다. 일상적인 조회와 상태 저장은
기존 Python 모듈에서 관리한다. 이번 변경은 운영 자동 적용이나 실행 경로를 추가하지 않는다.
app/schema.py가 업무별 V001 파일을 읽어 메모리 DB에 기준 구조를 만든다.
영구 DB는 mode=rw로 기존 파일만 열고 열 정의를 대조한다. 파일·테이블 누락 또는
구조 불일치 시 점검을 중단한다. 신규 볼륨 초기화는 승인 후 V001로 별도 수행한다.

격리 검증: 저장소 루트에서 python -B -m unittest discover -s tests -p test_sql.py

## STD-001 v1.15 전환 기록

2026-12-25 기준 원본 7efa13a와 [경로 전환 커밋 0da1337](https://github.com/maul5/pod-rebalancer/commit/0da13371a0ce864c6fdc1854b39007e69991664b)을 대조했다.
아래 6개 파일은 모두 무시 규칙 없음, Git 추적 및 커밋 완료, GitHub main 게시 확인,
작업본 미반영 변경 없음, 이전 버전과 내용 동일이다.

| 종류 | 경로 (admin, public 각각 1개) | 버전 | 격리 SQLite 검증 | 실제 개발·운영 DB 적용 |
|---|---|---|---|---|
| DDL | backend/{admin,public}/ddl/ | V001 | 기존 Python 구조와 일치 | 미실행 |
| DML | backend/{admin,public}/dml/ | V002 | 중복 방지·롤백 확인 | 미실행 |
| 가상 자료 | test/seed/{admin,public}/ | V001 | 각 2행, 반복 실행 추가 0행 | 미실행 |

0da1337은 경로만 전환했다. 후속 Dockerfile과 JEONG-CI는 두 V001 DDL만
이미지에 복사한다. DML과 시험 자료는 포함하지 않는다. 이전 이미지 복구 시 기존 PVC를 유지한다.
