# backend

MQTT 구독·저장, DB, REST API, SSE 기반 실시간 알림, 출동 알림 발송.

- 입력: 엔진이 발행하는 MQTT 메시지 → [MQTT 메시지 규격서](https://docs.google.com/document/d/1IC5NPZc2t74nnrA2kH7XhERFyG2w68dWjfR_NBA9ugA)
- 출력: 웹용 API / SSE → [API 설계서](https://docs.google.com/document/d/1ZdEd1qQpPxYBZ21JE0b4eYpRaWI70soh7Z_xQDmAwcM)
- DB: [데이터베이스 설계서](https://docs.google.com/document/d/1R-oqP8MymziAk1PY3bsvz74Sq7DC9USO8xCNoKDvta0) v0.7 보완(2026-12-10) 기준
- 프레임워크·DB: Python 3.12, FastAPI, aiomqtt, PostgreSQL 17(RDS 17.12, 로컬 컨테이너 postgres:17, 12/10 확정), SQLAlchemy 2.0(async, asyncpg) · Alembic
- 컨테이너: `Dockerfile`(python:3.12-slim-bookworm), 루트 `compose.yaml`의 `backend` 서비스(profiles local). 아래 "컨테이너로 실행"

## 폴더

| 경로 | 내용 |
|---|---|
| `app/db/models.py` | 테이블 5개 (cameras, detection_frames, operators, dispatches, events) |
| `app/db/seed.py` | 카메라 시드 (cam1·cam2, 멱등) |
| `alembic/versions/` | 마이그레이션. `0001`: 테이블 5개·인덱스 11개 생성 |
| `app/main.py`, `app/__main__.py` | FastAPI 진입점. lifespan에서 MQTT 구독·detections 저장·보관 기간 삭제 작업 시작 (`python -m app`) |
| `app/api/health.py` | H-01 `GET /api/v1/health` (인증 없음, 200 `{"status":"ok"}`) |
| `app/mqtt/schemas.py` | MQTT 메시지 검증 (Pydantic, 모르는 필드 무시·모르는 열거값 통과·major 불일치 버림) |
| `app/mqtt/subscriber.py` | MQTT 구독 루프 (고정 client ID, clean_session=false, 끊기면 재접속) |
| `app/ingest/` | 저장 로직. `service.py` 메시지 처리, `events.py` events upsert·engine_offline 종료, `detections.py` 프레임 저장·삭제, `status.py` engine_status, `cleanup.py` 주기 삭제 |
| `tests/test_schema.py` | 스키마 스모크 테스트 (샘플 메시지 저장, CHECK·FK 확인) |
| `tests/test_mqtt_schemas.py` | MQTT 메시지 검증 테스트 (DB 불필요) |
| `tests/test_health.py` | H-01·바인딩 주소 테스트 (DB 불필요) |
| `tests/test_ingest.py` | 저장 테스트 (중복 제거, 순서 뒤바뀜, start 유실, engine_offline, 삭제) |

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
| `MQTT_HOST` | 브로커 주소. 필수. 로컬 `localhost`, AWS는 터널 안 주소 |
| `MQTT_PORT` | 기본 1883. AWS는 8883 |
| `MQTT_CLIENT_ID` | 기본 `backend-1`. 고정 값이어야 꺼져 있던 동안의 events를 브로커가 쌓아 둠. 같은 ID로 두 개를 띄우면 서로 접속을 끊음 |
| `MQTT_USERNAME`, `MQTT_PASSWORD` | 브로커 계정 (AWS `backend`). 로컬은 비움 |
| `MQTT_CA_PATH` | 팀 자체 CA 파일 경로. 값이 있으면 TLS로 접속 |
| `BACKEND_HOST`, `BACKEND_PORT` | uvicorn 바인딩. 기본 `127.0.0.1`, `8000`. 컨테이너는 Dockerfile이 `BACKEND_HOST=0.0.0.0` |
| `DETECTION_RETENTION_HOURS` | detection_frames 보관 시간 (recv_ts 기준). 기본 6 |
| `DETECTION_CLEANUP_INTERVAL_SEC` | 삭제 주기. 기본 600 (10분) |
| `DETECTION_CLEANUP_BATCH_LIMIT` | 1회 삭제 행 수 상한. 기본 100000. 넘는 행은 다음 주기에 지움 |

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

### 백엔드 실행 (MQTT 구독·저장)

```bash
docker compose up -d mosquitto                   # 루트에서. 로컬 브로커 (1883, 익명)
cd backend
set -a; source ../.env; set +a                   # DATABASE_URL, MQTT_HOST 등
python -m app                                    # http://127.0.0.1:8000, Ctrl+C로 종료
```

`uvicorn app.main:app`으로 직접 띄우면 Windows에서 aiomqtt가 동작하지 않습니다(ProactorEventLoop). `python -m app`은 SelectorEventLoop로 띄웁니다.

uvicorn 워커는 1개로 고정합니다(`--workers`를 쓰지 않음). 워커가 여럿이면 같은 `MQTT_CLIENT_ID`로 서로 접속을 끊고, SSE 재전송 버퍼(3.15)도 프로세스마다 따로 생깁니다. 같은 이유로 컨테이너와 `python -m app`을 동시에 띄우지 않습니다.

샘플 발행으로 저장을 확인합니다(PowerShell, 루트에서).

```powershell
$publisher = '.\docs\interface\samples\publish_samples.ps1'
powershell -ExecutionPolicy Bypass -File $publisher -Scenario intrusion   # 두 번 실행해도 events 1행
powershell -ExecutionPolicy Bypass -File $publisher -Scenario basic       # status·detections
powershell -ExecutionPolicy Bypass -File $publisher -Scenario offline     # 진행 중 이벤트 engine_offline 종료
powershell -ExecutionPolicy Bypass -File $publisher -Scenario status      # online으로 복구
```

```bash
# 루트에서, .env를 불러온 셸
docker compose exec postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  -c "select event_id, type, state, last_seq, end_reason, quick_status, clip_status from events"
```

### 컨테이너로 실행

루트에서 실행합니다. `.env`에 `POSTGRES_USER`·`POSTGRES_PASSWORD`·`POSTGRES_DB`가 필요합니다. 컨테이너 안 접속 주소는 compose가 덮어씁니다(`DATABASE_URL` → `postgres:5432`, `MQTT_HOST` → `mosquitto`). 그래서 `.env`의 `DATABASE_URL`·`MQTT_HOST`는 PC에서 `python -m app`으로 실행할 때 쓰던 `localhost` 값 그대로 둡니다.

```bash
docker compose --profile local build backend                              # 이미지 빌드
docker compose --profile local up -d postgres mosquitto                   # DB·브로커 먼저
docker compose --profile local run --rm backend alembic upgrade head      # 마이그레이션 (기동 때 자동으로 하지 않음)
docker compose --profile local run --rm backend python -m app.db.seed     # cam1·cam2 등록
docker compose --profile local up -d backend                              # 마이그레이션 뒤 기동
docker compose ps backend                                                 # STATUS (healthy)
curl http://127.0.0.1:8000/api/v1/health                                  # {"status":"ok"}
docker compose logs -f backend
docker compose --profile local down                                       # 정리 (-v 를 붙이면 DB 볼륨도 지움)
```

- 마이그레이션 전에 backend를 띄우지 않습니다. 테이블이 없으면 MQTT 구독 작업이 시작하자마자 끝나는데, 헬스체크는 프로세스만 보므로 healthy로 표시됩니다. 이 상태가 되면 마이그레이션 뒤 `docker compose restart backend`로 다시 띄웁니다. 시드는 backend가 떠 있는 동안 돌려도 됩니다(등록 카메라 목록을 30초마다 다시 읽음).
- 포트는 `127.0.0.1:8000`에만 엽니다. AWS app-server용 compose는 infra가 따로 관리합니다(호스트에 포트를 열지 않고 Nginx가 프록시).
- healthcheck는 H-01(`/api/v1/health`)을 5초마다 호출합니다(timeout 3s, 10회, start_period 10s). slim 이미지에 curl이 없어 python으로 호출합니다. 이 응답은 프로세스가 살아 있는지만 보며 DB·MQTT 연결은 보지 않습니다.
- `POSTGRES_PASSWORD`는 compose가 `DATABASE_URL`에 그대로 넣으므로 `@ : / ? #` 등이 있으면 접속에 실패합니다. 영문·숫자로 쓰거나 URL 인코딩이 필요 없는 값으로 정합니다.
- 이미지 안에서는 root가 아닌 `backend` 사용자로 실행하고, `.env`는 이미지에 넣지 않습니다(`.dockerignore`).

### 테스트

```bash
cd backend
alembic upgrade head && pytest -q
```

`DATABASE_URL`이 없으면 DB 테스트는 건너뜁니다. `test_schema.py`는 시드 전 빈 DB가 필요하니 개발 DB와 다른 테스트 DB를 쓰는 것을 권장합니다. `test_schema.py`는 트랜잭션을 롤백하고, `test_ingest.py`는 임시 카메라(`t-xxxxxxxx`)를 만들어 쓰고 끝나면 그 카메라의 행을 지웁니다.

## 스키마 규칙

- 시각은 UTC epoch 밀리초 BIGINT. DB 기본값 없이 앱이 넣습니다.
- 열거값은 모두 TEXT이고 DB CHECK가 없습니다. 허용 목록은 API 입력(Pydantic)에서 검증합니다. MQTT에서 오는 `type`·`state`·`end_reason`·`ts_source`는 모르는 값도 저장합니다(MQTT 규격서 1.4).
- DB CHECK는 두 개뿐입니다.
  - `cameras.camera_id`: 소문자·숫자·하이픈(`[a-z0-9-]+`)
  - `events.false_positive_type`: `operator_label`이 `FALSE_POSITIVE`일 때만 값이 있고, 그때는 필수
- events·detection_frames는 cameras FK라 등록되지 않은 카메라의 메시지는 저장되지 않습니다(구독 쪽에서 경고 로그만 남김, 3.14).
- `operators.user_id`, `dispatches.dispatch_id`는 TEXT이고 값은 백엔드가 발급하는 UUID v4 문자열입니다.
- detection_frames는 `recv_ts` 기준 6시간이 지난 행을 주기적으로 지웁니다(삭제 작업은 3.14 이후). `(recv_ts)` 인덱스가 이 용도입니다.

## MQTT 저장 규칙 (3.14)

기준: MQTT 메시지 규격서 v0.9 보완 4.3, 데이터베이스 설계서 v0.7 보완 2장·4장.

- 구독: `cctv/+/detections` QoS 0, `cctv/+/events`·`cctv/+/status` QoS 1. MQTT 3.1.1, clean_session=false
- 버리는 메시지(경고 로그): JSON 오류, 필수 필드 누락, `schema_version` major가 1이 아님, 토픽과 payload의 `camera_id`가 다름, 등록되지 않은 `camera_id`
- 모르는 필드는 무시하고, 모르는 열거값(type·state·end_reason·ts_source)은 저장만 하고 저장 후 훅(3.15 SSE)은 부르지 않음
- events는 한 문장 upsert로 저장
  - 처음 보는 `event_id`면 state와 상관없이 생성. start가 아니면 `quick_status` SKIPPED, `vlm_input` null
  - start면 `vlm_input` = {snapshot, bbox, frame_objects}, snapshot이 있으면 `quick_status` PENDING(없으면 SKIPPED)
  - `clip_status`는 loitering·fall만 PENDING, 나머지 null
  - 이미 있으면 `last_seq`보다 큰 seq만 반영. 이미 end인 이벤트는 end만 반영(start·update 무시)
  - 갱신 컬럼: state, last_seq, last_event_ts, ended_at, end_reason, updated_at. 나머지는 생성 때 값 유지
- status는 `cameras.engine_status`에 저장. LWT처럼 ts가 null이면 받은 시각으로 채움
- status offline이면 그 카메라의 진행 중 이벤트를 `end_reason` engine_offline으로 닫음. `ended_at` = max(그 카메라에서 마지막으로 받은 detections ts(메모리), 이벤트의 last_event_ts). 이후 엔진의 실제 end가 오면 엔진 값으로 덮어씀
- detections는 메모리 버퍼에 모아 1초마다 한 번에 INSERT(같은 프레임은 한 번만). 종료할 때 남은 버퍼를 저장
- events·status 저장 중 DB 연결이 끊기면 3초 간격으로 될 때까지 재시도. detections는 실패한 묶음을 버림

### 알려진 제한

- aiomqtt(paho)는 QoS 1 메시지를 받자마자 브로커에 확인(PUBACK)을 보냅니다. 받은 뒤 DB에 저장하기 전에 프로세스가 죽으면 그 메시지는 다시 오지 않습니다. start를 잃어도 다음 update·end로 이벤트는 만들어지고 snapshot·frame_objects만 잃습니다(quick_status SKIPPED).
- engine_offline의 마지막 detections ts는 메모리에만 있어서, 백엔드 재시작 직후에는 이벤트의 last_event_ts를 씁니다.
- 백엔드가 다시 접속하면 retain된 status를 다시 받습니다. 엔진이 offline 상태로 남아 있으면 그사이 쌓였던 events로 열린 이벤트도 바로 engine_offline으로 닫힙니다.
