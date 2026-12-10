# backend

MQTT 구독·저장, DB, REST API, SSE 기반 실시간 알림, 출동 알림 발송.

- 입력: 엔진이 발행하는 MQTT 메시지 → [MQTT 메시지 규격서](https://docs.google.com/document/d/1IC5NPZc2t74nnrA2kH7XhERFyG2w68dWjfR_NBA9ugA)
- 출력: 웹용 API / SSE → [API 설계서](https://docs.google.com/document/d/1ZdEd1qQpPxYBZ21JE0b4eYpRaWI70soh7Z_xQDmAwcM)
- DB: [데이터베이스 설계서](https://docs.google.com/document/d/1R-oqP8MymziAk1PY3bsvz74Sq7DC9USO8xCNoKDvta0) v0.7 보완(2026-12-10) 기준
- 프레임워크·DB: Python 3.12, FastAPI, aiomqtt, PostgreSQL 17(RDS 17.12, 로컬 컨테이너 postgres:17, 12/10 확정), SQLAlchemy 2.0(async, asyncpg) · Alembic
- 컨테이너화 시 `Dockerfile` 을 이 폴더에 두고 루트 `compose.yaml` 에 서비스 추가

## 폴더

| 경로 | 내용 |
|---|---|
| `app/db/models.py` | 테이블 5개 (cameras, detection_frames, operators, dispatches, events) |
| `app/db/seed.py` | 카메라 시드 (cam1·cam2, 멱등) |
| `alembic/versions/` | 마이그레이션. `0001`: 테이블 5개·인덱스 11개 생성 |
| `tests/test_schema.py` | 스키마 스모크 테스트 (샘플 메시지 저장, CHECK·FK 확인) |

## 의존성 설치

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate   # Git Bash (macOS·Linux는 .venv/bin/activate)
pip install -r requirements.txt
```

## 환경변수

값은 루트 `.env`에 둡니다. `.env.example`에는 이름만 있습니다.

| 이름 | 설명 |
|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://사용자:비밀번호@호스트:포트/DB이름`. RDS는 끝에 `?ssl=require` |

## 실행 방법

### 로컬 DB

```bash
docker compose --profile local up -d postgres   # 루트에서. .env에 POSTGRES_USER·PASSWORD·DB 필요
```

### DB 마이그레이션·시드

```bash
cd backend
set -a; source ../.env; set +a      # DATABASE_URL 불러오기
alembic upgrade head                # 최신 스키마 적용
alembic downgrade base              # 전부 되돌리기 (로컬 확인용)
alembic check                       # 모델과 마이그레이션 차이가 없는지 확인
python -m app.db.seed               # cam1·cam2 등록 (여러 번 돌려도 같음)
```

시드는 없는 카메라만 넣고 이미 있는 카메라는 건드리지 않습니다(웹에서 저장한 `roi_config`를 덮어쓰지 않음). `roi_config`에는 화면 전체 ROI(`roi-full`)와 쓰러짐 규칙만 들어가고 `config_version`·`updated_at`·`common`은 null입니다. MQTT로 발행하지 않으므로 웹에서 저장하기 전까지 엔진은 로컬 파일 설정으로 동작합니다.

모델을 바꾸면 `alembic revision --autogenerate -m "설명"`으로 새 파일을 만들고, CHECK·인덱스 이름을 직접 확인한 뒤 커밋합니다.

### 테스트

```bash
cd backend
alembic upgrade head && pytest -q
```

`DATABASE_URL`이 없으면 DB 테스트는 건너뜁니다. 테스트는 트랜잭션을 롤백해 데이터를 남기지 않습니다.

## 스키마 규칙

- 시각은 UTC epoch 밀리초 BIGINT. DB 기본값 없이 앱이 넣습니다.
- 열거값은 모두 TEXT이고 DB CHECK가 없습니다. 허용 목록은 API 입력(Pydantic)에서 검증합니다. MQTT에서 오는 `type`·`state`·`end_reason`·`ts_source`는 모르는 값도 저장합니다(MQTT 규격서 1.4).
- DB CHECK는 두 개뿐입니다.
  - `cameras.camera_id`: 소문자·숫자·하이픈(`[a-z0-9-]+`)
  - `events.false_positive_type`: `operator_label`이 `FALSE_POSITIVE`일 때만 값이 있고, 그때는 필수
- events·detection_frames는 cameras FK라 등록되지 않은 카메라의 메시지는 저장되지 않습니다(구독 쪽에서 경고 로그만 남김, 3.14).
- `operators.user_id`, `dispatches.dispatch_id`는 TEXT이고 값은 백엔드가 발급하는 UUID v4 문자열입니다.
- detection_frames는 `recv_ts` 기준 6시간이 지난 행을 주기적으로 지웁니다(삭제 작업은 3.14 이후). `(recv_ts)` 인덱스가 이 용도입니다.
