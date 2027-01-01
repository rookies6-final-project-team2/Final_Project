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
| `app/db/create_operator.py` | 요원 이름과 역할을 입력받아 계정을 생성하는 CLI |
| `app/security.py` | 비밀번호 생성·Argon2 해싱·검증, 세션 ID 생성·SHA-256 해싱 |
| `app/api/auth.py` | A-01~A-04 로그인·로그아웃·사용자 조회·세션 갱신 |
| `app/api/dependencies.py` | 로그인 사용자 확인과 역할별 접근 권한 검사 |
| `app/query/auth.py` | 요원 조회 및 세션 생성·조회·갱신·초기화 |
| `app/db/seed.py` | 카메라 시드 (cam1~cam4, 멱등) |
| `alembic/versions/` | 마이그레이션. `0001`에서 테이블 5개·인덱스 11개 생성, `0002`에서 `operators`에 세션 칼럼 3개와 세션 해시 UNIQUE 제약조건 추가 |
| `app/main.py`, `app/__main__.py` | FastAPI 진입점. lifespan에서 MQTT 구독·detections 저장·보관 기간 삭제·S-02 전송 주기 작업 시작, SSE 훅 연결 (`python -m app`) |
| `app/api/health.py` | H-01 `GET /api/v1/health` (인증 없음, 200 `{"status":"ok"}`) |
| `app/api/events.py` | E-01 `GET /api/v1/events` 쿼리 검증·응답, E-02 `GET /api/v1/events/{event_id}` 상세 |
| `app/api/labels.py` | L-01 `PUT`·`DELETE /api/v1/events/{event_id}/label` 라벨 저장·삭제, L-02 `GET /api/v1/labels` 라벨 목록 |
| `app/api/cameras.py` | C-01 카메라 목록, R-01·R-02 카메라별 ROI 설정 조회·저장 |
| `app/api/roi_schemas.py` | ROI 응답 모델 및 저장 요청 검증 |
| `app/api/stream.py` | S-01 `GET /api/v1/stream`, S-02 `GET /api/v1/stream/detections` (sse-starlette) |
| `app/api/errors.py`, `app/api/cursor.py` | 오류 본문 `{"error":{"code","message"}}` 핸들러, 목록 커서 |
| `app/query/` | E-01·E-02·C-01·R-01·R-02·L-01·L-02 SQL |
| `app/playback/` | E-02 녹화 구간(3.17). `ranges.py` 재생 범위·구간·공백, `timebase.py` 시각 변환, `client.py` MediaMTX `/list` 조회, `service.py` 반영 대기·상태 판정 |
| `app/realtime/hub.py` | S-01 알림 허브 (SSE id, 링 버퍼, 구독자 큐) |
| `app/realtime/live.py` | S-02 카메라별 최신 검출 |
| `app/mqtt/schemas.py` | MQTT 메시지 검증 (Pydantic, 모르는 필드 무시·모르는 열거값 통과·major 불일치 버림) |
| `app/mqtt/subscriber.py` | MQTT 구독 루프 (고정 client ID, clean_session=false, 끊기면 재접속) |
| `app/mqtt/publisher.py` | 구독 연결을 공유하는 ROI 설정 발행기. 최신 저장값 조회·재시도·재접속 복구 |
| `app/ingest/` | 저장 로직. `service.py` 메시지 처리, `events.py` events upsert·engine_offline 종료, `detections.py` 프레임 저장·삭제, `status.py` engine_status, `cleanup.py` 주기 삭제 |
| `tests/test_schema.py` | 스키마 스모크 테스트 (샘플 메시지 저장, CHECK·FK 확인) |
| `tests/test_mqtt_schemas.py` | MQTT 메시지 검증 테스트 (DB 불필요) |
| `tests/test_health.py` | H-01·바인딩 주소 테스트 (DB 불필요) |
| `tests/test_ingest.py` | 저장 테스트 (중복 제거, 순서 뒤바뀜, start 유실, engine_offline, 삭제, 커밋 뒤 훅 호출) |
| `tests/test_events_api.py` | E-01 필터·정렬·커서·include_total·updated_since, E-02 상세, C-01, R-01 (DB 필요) |
| `tests/test_labels_api.py` | L-01 저장·덮어쓰기·삭제와 알림, L-02 정렬·필터·커서 (DB 필요) |
| `tests/test_rois_api.py`, `tests/test_roi_validation.py` | R-01·R-02 응답, 저장 요청 검증 및 오류 처리 (DB 없이 실행) |
| `tests/test_rois_db.py` | R-02 전체 교체·동시 저장·롤백 및 R-01 재조회 (PostgreSQL 필요) |
| `tests/test_roi_mqtt.py` | R-02 저장부터 MQTT 재접속·백엔드 재기동 복구까지 검증 (로컬 PostgreSQL과 Mosquitto 필요) |
| `tests/test_sse_hub.py`, `tests/test_live_detections.py` | S-01 허브·S-02 (DB 불필요) |
| `tests/test_playback_*.py` | 녹화 구간 계산·설정·조회·상태 판정 (DB 불필요). `test_playback_integration.py`만 DB와 실제 MediaMTX 필요 |
| `tests/test_api_errors.py` | 400·404·405·500 오류 본문 (DB 불필요) |

## 의존성 설치

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate   # Git Bash (macOS·Linux는 .venv/bin/activate)
pip install -r requirements.txt
```

## W-03 개발용 조회 mock (#145)

`backend/`에서 의존성을 설치한 뒤 아래 명령으로 별도 서버를 실행한다.
DB·MQTT 설정 없이 사용할 수 있고 `python -m app`으로 실행하는 일반 서버에는 mock이 등록되지 않는다.

```bash
python -m uvicorn app.mock:app --host 127.0.0.1 --port 8001
```

웹에서 연결하려면 별도 PowerShell 창에서 저장소 루트 기준으로 실행한다.

```powershell
Set-Location web
npm ci
$env:VITE_ENABLE_MOCK = 'false'
$env:API_PROXY_TARGET = 'http://127.0.0.1:8001'
npm run dev
```

이 설정은 MSW를 끄고 모든 API 요청을 조회 서버로 보낸다. 실제 DB 이벤트와 출동 처리는 지원하지 않는다.
C-01(`GET /api/v1/cameras`)과 S-01(`GET /api/v1/stream`)은 404를 반환한다.
카메라 필터 목록이 비고 헤더에 연결 끊김이 표시되며 SSE는 5초마다 재연결을 시도한다.
목록·상세·ROI만 확인하려면 웹 실행 없이 아래 요청을 사용한다.

```bash
curl "http://127.0.0.1:8001/api/v1/events?type=intrusion&review_status=WAITING"
curl http://127.0.0.1:8001/api/v1/events/14500000-0000-4000-8000-000000000001
curl http://127.0.0.1:8001/api/v1/cameras/cam1/rois
```

### E-01 목록과 E-02 이벤트 상세

목록에서 얻은 `event_id`로 `GET /api/v1/events/{event_id}`를 호출한다.
시나리오는 고정되어 있어 조회 순서에 따라 바뀌지 않는다. 없는 ID에는 404 `EVENT_NOT_FOUND`를 반환한다.
아래 번호는 예시 URL의 마지막 두 자리에 넣는다.

| 끝 두 자리 | W-03에서 확인할 내용 |
| --- | --- |
| 01 | 침입, 판단 대기. 결정자와 출동 정보 없음 |
| 02 | 침입, 출동 안 함. 결정자·판단 시각 표시 |
| 03 · 13 | 침입, 같은 출동의 대상 7·8. 발송 완료, 인상착의 생성 중 |
| 04 · 14 | 침입, 같은 출동의 대상 104·114. 처리 완료, 대상별 인상착의 표시 |
| 05 | 배회, 구간 판정 요약·행동·출동 권고 |
| 06 | 쓰러짐 확인, 출동 권고 |
| 07 | 쓰러짐 오탐 의심. 즉시 판정은 사람, 구간 판정은 오탐으로 우선순위 LOW |
| 08 | 이탈. 01의 대상 101이 출입구에서 사라져 발생과 동시에 종료(`instant`). 관제 판단은 대기 |

이벤트 유형(`type`)과 탐지 진행 상태(`state`)는 별개다. 관제 판단은 목록의 `review_status`와
상세의 `review.status`, 출동 단계는 `dispatch_status`와 `dispatch.status`로 확인한다.
오탐 의심(`suspected_false_positive`)과 사람이 입력한 라벨(`operator_label`)도 독립적이다.

[기존 목록 예시](../docs/interface/mock/api/events_list.json) 3건도 포함한다.
진행 중 판정 대기, 즉시 판정 오탐 의심, 영상 보관 만료를 확인할 수 있다.
목록의 `clip_status`는 구간 **판정** 상태이며 상세의 `clip.status`는 **녹화** 상태다.

### 침입 시각과 로컬 영상 설정 (스냅샷·MP4 재생 시 필요)

24초·12fps 원본을 기준으로 대상 7은 198번째 프레임에 진입해 210에서 발생, 232에서 이탈한다.
대상 8은 각각 202, 214, 223이다(프레임 번호는 0부터 시작). 재생 요청 범위는 진입 10초 전부터
종료 10초 후까지다. 배회·쓰러짐은 판정 카드용 예시로 영상이 없다.

폴더를 지정하지 않으면 03·13은 가상 좌표를 사용한다. `clip.status`가 `ready`여도
`snapshot`과 `clip.url`은 null이며 E-04는 502를 반환한다.

재생하려면 [#145](https://github.com/rookies6-final-project-team2/Final_Project/issues/145) 작성자에게
팀 내부 채널로 원본 두 파일을 요청한다. 저장소 밖의 같은 폴더에 저장하고 기존 mock 서버를 중지한 뒤
`backend/`에서 실행한다. 폴더 경로는 따옴표 없이 입력한다.

```powershell
python -m pip install imageio-ffmpeg
$env:W03_SAMPLE_DIR = (Resolve-Path -LiteralPath (Read-Host '샘플 폴더 경로')).Path
Get-FileHash "$env:W03_SAMPLE_DIR\dataset-test.mp4", "$env:W03_SAMPLE_DIR\dataset-bbox-keyframes.json" | Format-List Path,Hash
python -m uvicorn app.mock:app --host 127.0.0.1 --port 8001
```

서버는 영상 처리 전에 두 파일의 SHA-256을 확인한다. 파일이 없거나 아래 값과 다르면 파일명을 표시하고
시작을 중단한다. JSON 줄바꿈만 바뀌어도 해시가 달라지므로 원본을 그대로 사용한다.

- `dataset-test.mp4` · `5E993CAA1F5A5F07E26A6E03A8369E8F73092AB3679D3513FA15835E9BFAE536`
- `dataset-bbox-keyframes.json` · `5CD64D9DA43B66EEBBB2A76FF616AD174B99DBE1EA4639EA974DEB0B7906403D`

서버는 시작할 때 두 대상의 발생 프레임을 JPEG로 추출해 메모리에만 보관한다.
`snapshot.url`은 같은 서버의 상대 경로이며 `snapshot.bbox`는 해당 프레임의 정규화 좌표다.
원본 영상과 좌표 파일은 커밋하지 않는다.

### E-04 구간 영상 재생

서버 시작 시 원본을 변경하지 않고 임시 폴더에 H.264 MP4를 만든다. 정상 종료 시 임시 파일을 정리한다.
영상·스냅샷·검출 좌표는 03과 13 두 건에만 연결한다. 나머지 11건에는 재생 구간이 없다. 녹화 중간 단절은 제외했다.

| ID 끝 두 자리 | 재생 방법 | 영상 범위 |
| --- | --- | --- |
| 13 (B · 대상 8) | `clip.url` 직접 재생 또는 E-04 | 마지막 빈 프레임을 복제해 종료 후 10초까지 재생. 녹화 공백 없음 |
| 03 (A · 대상 7) | E-04 | 원본 24초에서 재생 종료. 남은 구간은 E-02 `clip.gaps`에 표시 |

03의 검출 공백 중에는 영상이 계속 재생된다. 연장한 빈 화면에는 추가 검출이 없다.
박스를 그릴 때는 `segments[0].start_at + video.currentTime * 1000`으로 E-03의 시각을 찾는다.

다른 PowerShell 창에서 아래 명령을 차례로 실행한다. Range 요청은 206, 전체 영상 요청은 200이다.
`segment_start_at`은 생략하거나 E-02의 `segments[0].start_at`을 사용한다.

```powershell
$hostUrl = 'http://127.0.0.1:8001'
$events = "$hostUrl/api/v1/events"
$a = "$events/14500000-0000-4000-8000-000000000003"
$b = "$events/14500000-0000-4000-8000-000000000013"
Invoke-RestMethod "${events}?include_total=true"
Invoke-RestMethod "$hostUrl/api/v1/cameras/cam1/rois"
$detail = Invoke-RestMethod $a
Invoke-RestMethod "$a/detections?step=5"
$start = $detail.clip.segments[0].start_at
curl.exe -s -D - -o NUL -r 0-99 "$a/clip?segment_start_at=$start"
"$a/clip"
"$a/clip?segment_start_at=$start"
$hostUrl + (Invoke-RestMethod $b).clip.url
```

마지막 세 주소를 브라우저에서 열어 재생·탐색합니다. A는 17.50초 후 녹화가 끝납니다. B는 마지막 빈 프레임을 연장해 21.75초 동안 재생됩니다.

```powershell
curl.exe -i "$events/c4e7b913-5a2f-4d86-b0e1-9f3a7c2d8e45/clip" # 409 CLIP_RECORDING
curl.exe -i "$events/3f1c2a9e-6b1d-4c3e-9a51-2d7c0f8e4b11/clip" # 404 CLIP_EXPIRED
curl.exe -i "$events/14500000-0000-4000-8000-000000000005/clip" # 404 CLIP_UNAVAILABLE
curl.exe -i "$a/clip?segment_start_at=0" # 404 CLIP_SEGMENT_NOT_FOUND
# 서버 창에서 Ctrl+C로 중지하고 $env:W03_SAMPLE_DIR = $null 설정 후 서버를 재시작한다.
# 아래 요청은 이 창에서 실행한다.
curl.exe -i "$a/clip" # 502 UPSTREAM_ERROR
```

### E-03 구간 검출 조회

```bash
curl "http://127.0.0.1:8001/api/v1/events/14500000-0000-4000-8000-000000000003/detections?step=3"
```

- `W03_SAMPLE_DIR`를 설정하면 근거 프레임과 같은 키프레임 JSON을 보간한다. 미설정 시에는
  화면 개발용 가상 경로를 사용한다. 두 경우 모두 768×432, 12fps이고 신뢰도 0.9는 예시값이다.
- `frames[]`는 E-02의 대상 한 명만 담는다. 끝번호 03과 13으로 같은 시각의 두 대상을 비교할 수 있다.
  `ts`는 UTC epoch 밀리초, `bbox`는 정규화한 [x1, y1, x2, y2]다. 대상이 보이지 않으면
  `bbox`와 `conf`는 null이다.
- `gaps[]`는 검출 데이터가 없는 구간이다. `start_ts` 이상 `end_ts` 미만에서는 이전 박스를 숨긴다.
  03은 발생 0.5초 후부터 0.5초 동안 검출만 끊긴다. 원본이 끝난 뒤에도 검출은 없으며,
  검출 샘플이 없는 이벤트는 전체 재생 범위가 공백이다.
- `step`은 공백을 계산한 뒤 남은 프레임에서 매 N번째 항목을 반환한다(첫 항목부터, 기본 1).
  양의 정수가 아니면 400 `INVALID_PARAMETER`, 미등록 이벤트는 404 `EVENT_NOT_FOUND`다.

### R-01 ROI 조회

- `cam1`은 `roi-store`(매장 내부), `roi-entrance`(출입구), `roi-full`(화면 전체)을 반환한다.
  W-03에서 이벤트의 `roi_id`와 일치하는 항목을 찾아 `name`과 `polygon`을 사용한다.
  각 점은 영상 좌상단 기준으로 정규화한 `[x, y]`다. 실제 영상 표시 영역의 너비와 높이를 각각 곱해 그린다.
- `cam2`는 최초 저장 전 상태로 `roi-full`만 반환한다. 두 카메라 모두 엔진 적용 정보는 `applied=null`이다.
- 형식이 잘못된 ID는 400 `INVALID_PARAMETER`, 미등록 ID는 404 `CAMERA_NOT_FOUND`를 반환한다.
  `app.mock`은 조회 전용이므로 PUT은 405를 반환한다.

## 실제 서버 R-02 ROI 설정 저장

`PUT /api/v1/cameras/{camera_id}/rois`는 해당 카메라의 설정 전체를 교체한다.
R-01 GET에서 받은 `config_version`(최초에는 null), `common`, `rois`를 보낸다.
최초 조회에서 `common`이 null이면 웹은 `track_lost_ms=1500`, `cooldown_ms=10000`을 채운다.
`common`과 각 규칙에 서버 전용 `min_conf`를 보내면 안 된다.

- 카메라마다 `roi-full`은 정확히 하나이며 쓰러짐(`fall`) 규칙 하나만 둔다. 영역 축소와 비활성화는 허용한다.
- 일반 ROI에는 `intrusion`, `loitering`, `leaving` 중 하나 이상을 둔다. 같은 유형은 ROI마다 한 번만 허용한다.
- 비활성화된 ROI에도 같은 규칙을 적용한다. 위반 시 요청 전체를 400 `INVALID_PARAMETER`로 거부하고 기존 설정과 버전을 유지한다.

다각형은 꼭짓점이 3개 이상이고 넓이가 0보다 커야 한다. 규칙의 `schedule`을
생략하거나 null로 보내면 상시로 처리한다. 시간대를 지정할 때는 `tz`에 `Asia/Seoul`을 사용하고
`windows`에 요일과 시작·종료 시각이 있는 구간을 하나 이상 보낸다.

| 응답 | 처리 |
|---|---|
| 200 | R-01과 같은 형식으로 저장 결과 반환. 버전은 1부터 증가하며 `updated_at`은 서버 시각(epoch ms) |
| 400 `INVALID_PARAMETER` | 카메라 ID 형식, 필수 필드, 좌표, 배회 시간(10~600초) 등 확인 |
| 404 `CAMERA_NOT_FOUND` | 등록 카메라 목록 확인 |
| 409 `CONFIG_CONFLICT` | 다른 요청이 먼저 저장함. GET으로 최신 설정을 확인하고 다시 편집 |

### R-01·R-02 저장 버전과 적용 상태

응답 최상위 `config_version`은 DB에 저장된 버전이다. `applied`는 같은 카메라의
`cameras.engine_status`에 기록된 최신 엔진 보고값에서 출처와 버전만 가져온다.

| 엔진 상태 | `applied` 예시 |
|---|---|
| 첫 status 수신 전, offline 또는 출처 불명 | `null` |
| 판정 설정 없음 | `{"config_source":"none","config_version":null}` |
| 초기 파일 사용 중 | `{"config_source":"file","config_version":1}` |
| MQTT 설정 사용 중 | `{"config_source":"mqtt","config_version":2}` |

R-02는 엔진의 적용을 기다리지 않는다. 예를 들어 v2 저장 직후에는 `applied`가 여전히 MQTT v1일 수 있다.
엔진의 다음 status가 저장된 뒤 R-01로 다시 조회한다. `applied.config_source`가 `mqtt`이고
`applied.config_version`이 저장 버전과 같아야 해당 웹 설정의 적용을 확인할 수 있다.

### ROI 발행과 복구

R-02의 200은 PostgreSQL의 `cameras.roi_config`에 저장이 완료됐다는 뜻이다.
커밋 후에만 카메라 ID를 발행 대기 목록에 넣는다. 브로커가 끊겨도 응답은 200이며
400·404·409 또는 롤백된 요청은 발행을 요청하지 않는다.

발행기는 DB에서 최신 전체 설정을 읽어 `cctv/{camera_id}/config/roi`에 QoS 1,
retain으로 보낸다. 같은 카메라의 대기 알림은 합치므로 연속 저장 시 중간 버전은
생략될 수 있다. PUBACK은 브로커 수신 확인이다. 엔진 적용 여부는 R-01의 `applied`로 확인한다.

- 최초 접속과 재접속마다 저장 완료된 카메라를 다시 조회해 발행한다. 커밋 직후
  백엔드가 종료됐거나 브로커가 retained 메시지를 잃었어도 저장된 버전과 시각을 그대로 쓴다.
- 발행 타임아웃은 5초다. 목록 조회 실패와 일시적인 개별 조회·발행 실패는 3초 후 재시도한다.
  최초 저장 전 시드는 생략한다. 손상된 설정은 경고를 남기고 건너뛰며 기존 retained 메시지를 유지한다.
- `common.min_conf`는 발행 시에만 카메라별 값 → 공통값 → 0.10 순으로 채운다.
  DB와 웹 응답에는 넣지 않으며 엔진의 탐지 임계값과 별도로 관리한다.

**임계값만 바꿀 때 새 버전을 발급하는 절차가 마련되기 전까지 운영 환경에서는
`ROI_MIN_CONF=0.10`, `ROI_MIN_CONF_OVERRIDES='{}'`를 유지한다.**
임계값만 바꾸고 재시작하면 같은 `config_version`과 `updated_at`에 다른 `min_conf`가 실릴 수 있다.

카메라별 예외까지 반영한 판정 기준(`ROI_MIN_CONF`)은 엔진의 탐지 기준(`DETECTION_CONF`) 이상으로 두는 것을 권장한다.
엔진이 탐지 단계에서 제외한 객체는 판정 기준을 낮춰도 되살릴 수 없다. 두 서비스가 서로의 설정을
검사하지 않으므로 카메라별 실제 적용값을 비교한다.

**백엔드를 재시작하기 전에 두 환경변수를 확인한다.** `ROI_MIN_CONF_OVERRIDES`의 JSON 형식이나
카메라 ID가 잘못됐거나 공통값·개별값이 허용 범위를 벗어나면 백엔드 전체가 기동에 실패한다.
예를 들어 개별값에 숫자 대신 `true`를 넣으면 웹 API와 MQTT 이벤트 수신·저장도 시작되지 않는다.

### 개발·시연 DB 초기화

운영 복구는 기존 버전과 설정을 보존하는 백업 복원을 우선한다. 개발·시연 환경에서
버전을 1부터 다시 시작해야 한다면 다음 순서를 따른다.

1. 대상 DB·브로커·카메라 ID를 확인하고 DB와 해당 ROI retained 메시지를 백업한다.
2. 백엔드 발행기와 대상 엔진을 중지한다. 재접속 시 이전 설정이 다시 발행되지 않도록 한다.
3. 대상 DB를 초기화하고 마이그레이션과 카메라 시드를 적용한다.
4. 대상 카메라의 `cctv/{camera_id}/config/roi`에만 빈 retained 메시지를 보내 이전 값을 제거한다.
   다른 카메라, 다른 토픽과 브로커 전체 데이터는 유지한다.
5. 백엔드와 엔진을 다시 시작한다. 엔진이 이전 버전을 기억하면 새 버전 1을 무시할 수 있으므로
   대상 엔진의 이전 적용 상태도 초기화한다.
6. 최초 저장 후 DB와 브로커의 버전·시각이 같은지 확인한다. R-01의 `applied`에서 MQTT 출처와 적용 버전도 확인한다.

### R-01·R-02 테스트

`backend`에서 가상환경을 활성화하고 기존 로컬 PostgreSQL의 마이그레이션된
`app` DB를 가리키도록 `DATABASE_URL`을 설정한다. 호스트에서 Docker DB에 연결할 때는
호스트 주소로 `127.0.0.1`과 게시된 포트를 사용한다.

```sh
python -m pytest -q tests/test_roi_validation.py tests/test_rois_api.py tests/test_rois_db.py tests/test_mock_rois.py
python -m pytest -q tests/test_roi_settings.py tests/test_roi_publisher.py tests/test_mqtt_subscriber.py
```

`DATABASE_URL`이 없으면 DB 통합 테스트는 생략된다. 통합 테스트는 임시 카메라
(`t-*`)를 등록하고 종료 시 해당 행만 삭제한다. 동시 저장 검증에는 독립된 연결 두 개가 필요하다.

### Playback 실연동 테스트

저장된 녹화가 있는 MediaMTX에서 `/list` 원본과 E-02 응답을 대조한다. 녹화는 읽기만 하며 서버를 멈추지 않는다.
DB에는 임시 카메라(`t-*`)와 이벤트를 만들고 끝나면 지운다. `DATABASE_URL`은 위 DB 테스트와 같이 설정한다.

```powershell
# backend 폴더에서 실행. GPU 서버는 SSH 터널을 연 뒤 그 주소를 넣는다.
$env:TEST_PLAYBACK_URL = "http://127.0.0.1:9996"
$env:TEST_PLAYBACK_PATH = "cam1"
try {
    python -m pytest -q -rs -s tests/test_playback_integration.py
} finally {
    Remove-Item Env:TEST_PLAYBACK_URL, Env:TEST_PLAYBACK_PATH
}
```

연속 녹화, 1시간 파일 경계, 송출 재시작 지점, 녹화가 없는 시간을 녹화 목록에서 찾아 확인한다.
알맞은 지점이 없으면 해당 시험은 이유를 남기고 건너뛰므로, 건너뛴 항목은 확인한 것으로 기록하지 않는다.

| 날짜 · 커밋 | 환경 · 경로 | 보정값 | 연속 | 파일 경계 | 재시작 | 녹화 없음 |
|---|---|---|---|---|---|---|
| 12/30 · `feature/277-event-clip` | 로컬 MediaMTX v1.21.4 · cam1 | 0ms | 통과 | 통과 | 통과(두 구간, 시작 1ms 전 요청은 404) | 통과 |
| | GPU 서버 · cam1 (#296 적용 뒤 녹화) | 0ms | | | | |

남은 확인: 배포 백엔드에서 `10.8.0.2:9996` 접속.

### ROI 발행·장애 복구 통합 테스트

기존 Docker PostgreSQL(5432, `app` DB)과 Mosquitto(1883)를 실행한 상태에서
`backend` 가상환경을 사용한다. `DATABASE_URL`은 위 DB 테스트와 같은 로컬 주소로 설정한다.
두 변수 중 하나라도 없으면 이 통합 테스트를 건너뛴다. 호스트는 `127.0.0.1` 또는 `localhost`만 허용한다.

```powershell
# backend 폴더에서 실행. TEST_MQTT_HOST는 이 테스트를 실행할 때만 지정한다.
$env:TEST_MQTT_HOST = "127.0.0.1"
try {
    python -m pytest -q -rs -s tests/test_roi_mqtt.py
} finally {
    Remove-Item Env:TEST_MQTT_HOST
}
```

테스트는 임시 카메라 한 대를 등록하고 해당 ID로 복구 목록과 발행 토픽을 제한한다.
공유 브로커는 계속 실행하며 전용 Client ID로 중복 접속해 테스트 연결만 끊는다.
신규 구독자로 최초·수정 저장, 연결 중단 중 연속 저장, retained 유실 후 재접속과
백엔드 lifespan 재시작 시의 전체 설정을 확인한다. DB 원본과 버전·시각도 비교한다.

정상 종료와 테스트 실패 시 임시 토픽에만 빈 retained 메시지를 보내 제거를 확인하고
임시 카메라 행을 삭제한다. 프로세스를 강제 종료했다면 실행 로그에서 임시 ID를 먼저 확인한다.
그 ID의 `cctv/{camera_id}/config/roi` retained와 `cameras` 행만 정리한다.
접두어로 일괄 삭제하거나 브로커·DB 전체를 초기화하지 않는다.

## 환경변수

로컬 설정은 루트 `.env`에 둡니다. 변수 이름과 설정 예시는 `.env.example`에서 확인합니다. PC에서 Python이나 pytest를 직접 실행할 때는 필요한 값을 해당 셸의 환경변수로 먼저 불러옵니다.

| 이름 | 설명 |
|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://사용자:비밀번호@호스트:포트/DB이름`. RDS는 끝에 `?ssl=require` |
| `MQTT_HOST` | 브로커 주소. 필수. 로컬 `localhost`, AWS는 터널 안 주소 |
| `MQTT_PORT` | 기본 1883. AWS는 8883 |
| `MQTT_CLIENT_ID` | 기본 `backend-1`. 고정 값이어야 꺼져 있던 동안의 events를 브로커가 쌓아 둠. 같은 ID로 두 개를 띄우면 서로 접속을 끊음 |
| `MQTT_USERNAME`, `MQTT_PASSWORD` | 브로커 계정 (AWS `backend`). 로컬은 비움 |
| `MQTT_CA_PATH` | 팀 자체 CA 파일 경로. 값이 있으면 TLS로 접속 |
| `ROI_MIN_CONF` | 이벤트 판정 공통 최소 신뢰도. 0~1 범위, 기본 0.10 |
| `ROI_MIN_CONF_OVERRIDES` | 카메라 ID별 판정 최소 신뢰도 JSON 객체. 기본 `{}`, 값은 0~1 범위의 숫자 |
| `BACKEND_HOST`, `BACKEND_PORT` | uvicorn 바인딩. 기본 `127.0.0.1`, `8000`. 컨테이너는 Dockerfile이 `BACKEND_HOST=0.0.0.0` |
| `DETECTION_RETENTION_HOURS` | detection_frames 보관 시간 (recv_ts 기준). 기본 120(5일, 12/17 6시간에서 늘림. 탐지 단계 오탐 후보를 서버가 꺼진 주말을 넘겨 모으기 위함) |
| `DETECTION_CLEANUP_INTERVAL_SEC` | 삭제 주기. 기본 600 (10분) |
| `DETECTION_CLEANUP_BATCH_LIMIT` | 1회 삭제 행 수 상한. 기본 100000. 넘는 행은 다음 주기에 지움 |
| `WEBRTC_BASE_URL` | C-01 `webrtc_url`의 기준 주소. `webrtc_url = {WEBRTC_BASE_URL}/{stream_path}/whep`. 로컬 MediaMTX는 `http://localhost:8889`, AWS는 `https://{host}/webrtc`. 비우면 `webrtc_url`은 null |
| `LIVE_DETECTIONS_INTERVAL_MS` | S-02 전송 주기(ms). 기본 200(초당 5회). WBS 5.5·5.7 실측 후 조정 |
| `PLAYBACK_BASE_URL` | 녹화를 조회할 MediaMTX Playback 주소. 기본 `http://127.0.0.1:9996`. 로컬 compose는 `http://mediamtx:9996`, 배포는 터널 안 `http://10.8.0.2:9996` |
| `PLAYBACK_USERNAME`, `PLAYBACK_PASSWORD` | Playback 계정. 둘 다 넣거나 둘 다 비움 |
| `PLAYBACK_TIMEOUT_SECONDS` | Playback 응답 제한 시간(초). 기본 3. 연결은 최대 1초 |
| `PLAYBACK_OFFSETS_MS` | 엔진 시각에 더할 카메라별 보정값(ms) JSON 객체. 기본 `{}`(0ms). cam1~cam4 모두 0(12/30 측정, #296·#310) |
| `SESSION_IDLE_TIMEOUT_MS` | 유휴 만료 시간(ms). 기본 1800000(30분). 0보다 커야 함 |
| `SESSION_ABSOLUTE_TIMEOUT_MS` | 최초 로그인부터 최대 세션 수명(ms). 기본 28800000(8시간). 유휴 만료 시간 이상이어야 함 |
| `SESSION_COOKIE_NAME` | 세션 쿠키 이름. 기본 `session_id`. 빈 이름은 허용하지 않음 |
| `SESSION_COOKIE_SECURE` | HTTPS에서만 쿠키를 전송할지 지정. 로컬 HTTP에서는 기본값 `false`, HTTPS 운영 환경에서는 `true`로 설정 |
| `SESSION_COOKIE_SAMESITE` | `strict`, `lax`(기본), `none` 중 하나. `none`은 `SESSION_COOKIE_SECURE=true` 필요 |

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
# alembic downgrade base            # 전체 스키마를 삭제하므로 폐기 가능한 로컬 DB에서 롤백을 검증할 때만 실행
alembic check                       # 모델과 마이그레이션 차이가 없는지 확인
python -m app.db.seed               # cam1~cam4 등록 (여러 번 돌려도 같음)
```

시드는 없는 카메라만 넣고 이미 있는 카메라는 건드리지 않습니다(웹에서 저장한 `roi_config`를 덮어쓰지 않음). `roi_config`에는 화면 전체 ROI(`roi-full`)와 쓰러짐 규칙(실험 전 임시 기본값 비율 1.2 · 유지 2초 · 종료 3초, 12/17 결정)만 들어가고 `config_version`·`updated_at`·`common`은 null입니다. 최초 저장 전 시드는 MQTT 발행과 복구에서 제외합니다.

**이미 등록된 cam2를 시연용으로 바꾸기 (12/14)**: 중간 발표 시연에서 cam2는 실습실 카메라 대신 야간 IR 쓰러짐 데이터셋 영상을 송출합니다(`compose.demo.yaml`). 시드는 이미 있는 카메라를 바꾸지 않으므로, 12/14 이전에 시드를 돌린 DB는 한 번 직접 고칩니다. 관제 웹의 카메라 이름과 VLM 요청의 `is_ir`가 이 값을 씁니다.
```bash
# 로컬 postgres 컨테이너 (RDS는 같은 SQL을 psql로 실행)
docker exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "UPDATE cameras SET name = '\''가상 카메라 2'\'', site = '\''야간 거리(IR)'\'', is_ir = true WHERE camera_id = '\''cam2'\'';"'
```
실습실 카메라로 되돌릴 때는 `name = '실습실 테스트 카메라', site = '실습실', is_ir = false`로 같은 SQL을 실행합니다.

**cam3 · cam4(교육장 카메라) 추가 (12/16)**: 시드에 cam3(교육장 출입구) · cam4(교육장 실내)를 더했습니다. 이미 시드를 돌린 DB(RDS 포함)는 `python -m app.db.seed`를 한 번 더 실행하면 cam3 · cam4만 추가되고 cam1 · cam2는 그대로입니다. 시드를 실행할 수 없으면 아래 SQL을 psql로 직접 실행합니다(`roi_config`는 `default_roi_config()`와 같은 값). RDS에 넣으면 웹 카메라 4칸이 모두 채워지므로, 팀 GPU 서버에서 cam3 · cam4 수신을 확인한 뒤 실행합니다(그 전에는 영상 없이 상태 확인 중으로 보임).
```sql
INSERT INTO cameras (camera_id, name, site, is_ir, stream_path, roi_config)
VALUES ('cam3', '교육장 출입구', '교육장', false, 'cam3', '{"config_version": null, "updated_at": null, "common": null, "rois": [{"roi_id": "roi-full", "name": "화면 전체", "polygon": [[0, 0], [1, 0], [1, 1], [0, 1]], "enabled": true, "rules": [{"type": "fall", "aspect_ratio_min": 1.2, "hold_ms": 2000, "clear_ms": 3000, "schedule": null}]}]}'::jsonb),
       ('cam4', '교육장 실내', '교육장', false, 'cam4', '{"config_version": null, "updated_at": null, "common": null, "rois": [{"roi_id": "roi-full", "name": "화면 전체", "polygon": [[0, 0], [1, 0], [1, 1], [0, 1]], "enabled": true, "rules": [{"type": "fall", "aspect_ratio_min": 1.2, "hold_ms": 2000, "clear_ms": 3000, "schedule": null}]}]}'::jsonb)
ON CONFLICT (camera_id) DO NOTHING;
```

**쓰러짐 규칙 임시 기본값 (12/17)**: 엔진은 쓰러짐 규칙에 `aspect_ratio_min` · `hold_ms` · `clear_ms`가 없으면 ROI 설정 전체를 무효로 봅니다. 그래서 시드의 기본 쓰러짐 규칙에 12/14 시연과 같은 임시 기본값(1.2 · 2000 · 3000)을 넣었습니다(판정 정의서 6.4). 12/17 이전에 시드를 돌린 DB(RDS 포함)는 웹에서 아직 저장하지 않은 카메라만 아래 SQL로 한 번 고칩니다(웹에서 저장한 설정은 건드리지 않음).
```sql
UPDATE cameras
SET roi_config = jsonb_set(roi_config, '{rois,0,rules,0}',
    '{"type": "fall", "aspect_ratio_min": 1.2, "hold_ms": 2000, "clear_ms": 3000, "schedule": null}'::jsonb)
WHERE roi_config->>'config_version' IS NULL
  AND roi_config#>>'{rois,0,roi_id}' = 'roi-full'
  AND roi_config#>'{rois,0,rules,0}' = '{"type": "fall", "schedule": null}'::jsonb;
```

모델을 바꾸면 `alembic revision --autogenerate -m "설명"`으로 새 파일을 만들고, CHECK·인덱스 이름을 직접 확인한 뒤 커밋합니다.

### 요원 계정 생성 (3.27)

`backend/`에서 `DATABASE_URL`이 가리키는 DB에 `0002` 이상이 적용됐는지 확인한 뒤 계정을 생성합니다.

```bash
alembic current
python -m app.db.create_operator
```

이름을 입력하고 역할을 선택합니다. 실행할 때마다 새 계정이 하나 생성됩니다.

| 번호 | 역할 | 로그인 아이디 예시 |
|---|---|---|
| 1 | 관제 요원(`OPERATOR`) | `operator001` |
| 2 | 출동 요원(`RESPONDER`) | `responder001` |

역할별로 기존 아이디의 가장 큰 번호에 1을 더합니다. 영문 대소문자와 숫자 중에서 무작위로 뽑은 16자 비밀번호는 발급 시 터미널에 한 번 표시합니다. DB에는 Argon2 해시만 저장합니다.

**요원마다 계정을 따로 만듭니다.** 한 계정에는 활성 세션이 하나만 유지되므로 발표 PC와 시연 PC를 동시에 사용할 때도 관제 계정을 각각 발급합니다.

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
docker compose --profile local run --rm backend python -m app.db.seed     # cam1~cam4 등록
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

`DATABASE_URL`이 없으면 DB 테스트는 건너뜁니다. `test_schema.py`는 시드 전 빈 DB가 필요하니 개발 DB와 다른 테스트 DB를 쓰는 것을 권장합니다. `test_schema.py`는 트랜잭션을 롤백하고, `test_ingest.py`·`test_events_api.py`·`test_labels_api.py`는 임시 카메라(`t-xxxxxxxx`)를 만들어 쓰고 끝나면 그 카메라의 행을 지웁니다. SSE·S-02·오류 형식 테스트는 DB 없이 돕니다.

#### 로그인·권한 테스트 (3.27)

`backend/`에서 실행합니다. 백엔드 서버와 MQTT 브로커를 따로 실행할 필요는 없습니다.

```bash
pytest tests/test_security.py tests/test_session_settings.py tests/test_create_operator.py tests/test_auth_query.py tests/test_auth_dependencies.py tests/test_auth_api.py tests/test_auth_db.py -v -rs
```

| 파일 | 검증 내용 |
|---|---|
| `test_security.py` | 비밀번호 생성·검증과 세션 ID 생성·해싱 |
| `test_session_settings.py` | 환경변수 기본값과 잘못된 설정 처리 |
| `test_create_operator.py` | 계정 발급과 아이디 중복 재시도 |
| `test_auth_query.py` | 메모리 SQLite에서 세션 조회·갱신·초기화와 만료 경계값 확인 |
| `test_auth_dependencies.py` | 쿠키 인증과 역할별 401·403 응답 |
| `test_auth_api.py` | A-01~A-04 요청·응답과 쿠키 발급·삭제 |
| `test_auth_db.py` | PostgreSQL에서 계정 발급부터 로그아웃까지, 재로그인과 만료된 세션 재사용 차단 |

`test_auth_db.py`는 `0002` 이상이 적용된 PostgreSQL 테스트 DB가 필요합니다. `DATABASE_URL`이 없으면 이 파일의 테스트를 건너뜁니다. 원본 데이터 없이 `operators`의 구조와 인덱스를 복사한 임시 테이블을 사용하고 테스트 종료 시 트랜잭션을 롤백합니다.

## 스키마 규칙

- 시각은 UTC epoch 밀리초 BIGINT. DB 기본값 없이 앱이 넣습니다.
- 열거값은 모두 TEXT이고 DB CHECK가 없습니다. 허용 목록은 API 입력(Pydantic)에서 검증합니다. MQTT에서 오는 `type`·`state`·`end_reason`·`ts_source`는 모르는 값도 저장합니다(MQTT 규격서 1.4).
- DB CHECK는 두 개뿐입니다.
  - `cameras.camera_id`: 소문자·숫자·하이픈(`[a-z0-9-]+`)
  - `events.false_positive_type`: `operator_label`이 `FALSE_POSITIVE`일 때만 값이 있고, 그때는 필수
- events·detection_frames는 cameras FK라 등록되지 않은 카메라의 메시지는 저장되지 않습니다(구독 쪽에서 경고 로그만 남김, 3.14).
- `operators.user_id`, `dispatches.dispatch_id`는 TEXT이고 값은 백엔드가 발급하는 UUID v4 문자열입니다.
- detection_frames는 `recv_ts` 기준 5일(120시간)이 지난 행을 주기적으로 지웁니다(삭제 작업은 3.14 이후). `(recv_ts)` 인덱스가 이 용도입니다.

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

## API·SSE (3.15 1차)

기준: [API 설계서](https://docs.google.com/document/d/1ZdEd1qQpPxYBZ21JE0b4eYpRaWI70soh7Z_xQDmAwcM) v0.7 보완 2.3·2.4·4장·4.1·5장·7.1·9장. A-01~A-04는 서버 세션을 사용합니다. Base URL은 `/api/v1`입니다.

| ID | 경로 | 내용 |
|---|---|---|
| H-01 | `GET /health` | `{"status":"ok"}` |
| A-01 | `POST /auth/login` | `login_id`와 `password`를 검증하고 HttpOnly 세션 쿠키와 사용자 정보를 반환(200) |
| A-02 | `POST /auth/logout` | 해당 세션을 초기화하고 쿠키 삭제. 쿠키가 없어도 204 |
| A-03 | `GET /auth/me` | 현재 로그인한 사용자의 `user_id`, `name`, `role` 반환(200) |
| A-04 | `POST /auth/session/renew` | 유효한 세션의 만료 시각 갱신(204) |
| E-01 | `GET /events` | 이벤트 목록. 항목 20개 필드(API 7.1), `items`·`next_cursor`(+`total_count`) |
| E-02 | `GET /events/{event_id}` | 이벤트 상세(API 7.2). `clip`은 아래 "E-02 녹화 구간", `snapshot`은 null(2차), `clip_assessment`는 배회·쓰러짐만(`clip_result`가 객체이고 DONE일 때 `last_success`), `dispatch`는 출동이 있을 때만. UUID 형식이 아니면 400 `INVALID_PARAMETER`, 없으면 404 `EVENT_NOT_FOUND`. 녹화 조회에 실패해도 200이고 `clip.status`가 `error` |
| C-01 | `GET /cameras` | 카메라 목록. `items`·`next_cursor: null` |
| R-01 | `GET /cameras/{camera_id}/rois` | 카메라별 ROI 설정과 엔진 적용 상태(`applied`) 조회. 최초 설정은 `roi-full`과 쓰러짐 규칙. 미등록 카메라는 404 `CAMERA_NOT_FOUND` |
| R-02 | `PUT /cameras/{camera_id}/rois` | 카메라별 ROI 전체 교체. 커밋 후 MQTT 발행 요청, 버전 충돌 시 409 |
| L-01 | `PUT /events/{event_id}/label` | 관제 라벨 저장. 다시 보내면 덮어씀. `PERSON`에 온 `false_positive_type`은 버리고 null로 저장. 오탐인데 종류가 없거나 값이 잘못되면 400 `INVALID_PARAMETER`, 없는 이벤트는 404 `EVENT_NOT_FOUND` |
| L-01 | `DELETE /events/{event_id}/label` | 관제 라벨 삭제. 204(라벨이 없어도 204) |
| L-02 | `GET /labels` | 라벨 목록. `started_at` 오래된 순. 근거 프레임 업로드 전까지 `snapshot`은 null |
| D-01 | `POST /dispatches` | 관제(`require_operator`). `{"event_ids":[...]}` 출동 확정 후 빈 출동 요원 자동 배치. 새 확정 201, 같은 목록 재시도 200. 다른 출동에 속한 이벤트가 섞이면 409 `ALREADY_DISPATCHED`(`details.items`), 출동 안 함인 이벤트가 섞이면 409 `ALREADY_REVIEWED`(`details.event_ids`), 없는 이벤트 404 `EVENT_NOT_FOUND`(`details.event_ids`) |
| D-02 | `POST /events/reject` | 관제. 출동 안 함. 전부 저장하거나 전부 저장하지 않음. 출동 확정된 이벤트가 섞이면 409 `ALREADY_REVIEWED`(`details.event_ids`), 이미 출동 안 함인 이벤트는 기존 값 유지(200) |
| D-03 | `GET /dispatches` | 출동 요원(`require_responder`). 본인에게 배치된 SENT·COMPLETED 출동, 발송 최신순. `status`·`cursor`·`size` |
| D-04 | `POST /dispatches/{dispatch_id}/complete` | 배치된 출동 요원 본인. SENT → COMPLETED. 다시 호출하면 기존 값 200, 발송 전 409 `DISPATCH_NOT_SENT`, 다른 요원 403, 없으면 404 `DISPATCH_NOT_FOUND`. 완료 뒤 대기 출동을 배치 |
| S-01 | `GET /stream` | SSE `event.created`·`event.updated`·`event.reviewed`·`dispatch.sent`·`dispatch.completed`·`camera.status`·`ping` |
| S-02 | `GET /stream/detections` | SSE `detections` (카메라별 최신 track_id·bbox) |

### 로그인·권한 및 세션 정책 (3.27)

**계정당 활성 세션은 1개입니다.** 다른 PC나 브라우저에서 같은 계정으로 다시 로그인하면 이전 세션은 즉시 무효화됩니다. 이전 세션을 사용한 다음 인증 요청은 401을 받습니다. 같은 브라우저 프로필에서 쿠키를 공유하는 탭은 같은 세션을 사용합니다.

- A-01은 `user_id`, `name`, `role`을 응답 본문에 담고 세션 ID는 HttpOnly 쿠키로 발급합니다. 쿠키 경로는 `/`이며 별도의 만료 일시를 지정하지 않습니다.
- A-03으로 새로고침 후 사용자와 역할을 확인합니다. 조회만으로는 만료 시간이 연장되지 않습니다.
- A-04는 현재 시각에 유휴 만료 시간(기본 30분)을 더한 시각과 최초 로그인 후 최대 수명(기본 8시간)이 끝나는 시각 중 이른 쪽으로 만료 시각을 갱신합니다. 세션 ID와 최초 생성 시각은 유지합니다. 어느 한쪽의 만료 시각에 도달하면 갱신할 수 없습니다.
- A-02는 요청 쿠키와 일치하는 세션의 아래 세 칼럼을 `NULL`로 초기화하고 쿠키를 삭제합니다. 이전 세션으로 로그아웃해도 새 세션은 유지됩니다.

| `operators` 칼럼 | 저장 내용 |
|---|---|
| `session_id_hash` | 세션 ID의 SHA-256 해시(`TEXT`, UNIQUE) |
| `session_created_at` | 최초 로그인 시각(`BIGINT`, UTC Unix epoch ms) |
| `session_expires_at` | 현재 만료 시각(`BIGINT`, UTC Unix epoch ms) |

#### 공통 권한 검사 및 클라이언트 연동

업무 API는 필요한 검사를 `app/api/dependencies.py`에서 가져와 FastAPI의 `Depends`로 지정합니다. 인증 라우터 등록만으로 다른 경로에 권한 검사가 적용되지는 않습니다.

| 함수 | 허용 대상 |
|---|---|
| `get_current_user()` | 유효한 세션을 가진 사용자 |
| `require_operator()` | 관제 요원(`OPERATOR`) |
| `require_responder()` | 출동 요원(`RESPONDER`) |

본인에게 배치된 출동인지 확인할 때는 업무 API에서 로그인한 사용자의 `user_id`와 출동의 `assigned_responder_id`를 추가로 비교합니다.

| 응답 | 조건과 처리 |
|---|---|
| 400 `INVALID_PARAMETER` | 필수 입력값 누락 또는 형식 오류 |
| 401 `UNAUTHORIZED` | A-01에서는 로그인 정보 불일치 안내. 인증이 필요한 요청에서는 세션 누락·만료·무효화에 해당하므로 웹·앱 연동 시 사용자 상태를 지우고 로그인 화면으로 이동 |
| 403 `FORBIDDEN` | 로그인한 사용자에게 필요한 권한이 없음 |

두 브라우저 프로필에서 같은 계정으로 차례로 로그인한 뒤 각각 A-03을 호출합니다. 먼저 로그인한 쪽은 401, 나중에 로그인한 쪽은 200이어야 합니다. 웹·앱 연동 시 401을 받은 쪽이 로그인 화면으로 돌아가는지도 확인합니다.

### E-01 쿼리

같은 키를 반복하면 OR, 다른 키끼리는 AND입니다. 값이 잘못되면 400 `INVALID_PARAMETER`입니다.

| 쿼리 | 값 |
|---|---|
| `camera_id` (반복) | 소문자·숫자·하이픈. 없는 카메라는 빈 목록 |
| `type` (반복) | intrusion, loitering, leaving, fall |
| `state` (반복) | open(ended_at null), closed |
| `review_status` (반복) | WAITING, REJECTED, DISPATCHED (reviewed_at·dispatch_id로 계산) |
| `priority` (반복) | NORMAL, LOW |
| `clip_status` (반복) | PENDING, DONE, FAILED, TIMEOUT |
| `label` (반복) | PERSON, FALSE_POSITIVE, none(라벨 없음). 생략하면 제한 없음 |
| `from`, `to` | started_at 범위(epoch ms), 양 끝 포함 |
| `sort` | desc(기본, 시작 최신순), asc, priority(NORMAL 먼저, 같으면 시작 최신순) |
| `updated_since` | updated_at이 이 값 이상인 이벤트. 있으면 sort와 상관없이 updated_at·event_id 오름차순 |
| `cursor` | 앞 응답의 `next_cursor`. 같은 쿼리에 cursor만 더함. 다른 sort의 커서는 400 |
| `size` | 1~100, 기본 20 |
| `include_total` | true면 같은 필터의 전체 개수 `total_count` |

정렬마다 DB 설계서 4장 인덱스로 키셋 조회합니다(OFFSET 없음). 같은 밀리초는 event_id로 순서를 정합니다. 1차에는 VLM·출동이 없어 `quick_status`·`clip_status`·`priority`는 저장값, `summary`·`dispatch_needed`·`dispatch_*`·`reviewed_at`은 null입니다. `operator_label`은 L-01로 저장한 값이고, 라벨이 없으면 null입니다.

### E-02 녹화 구간

재생 범위는 진입 10초 전부터 종료 10초 후까지입니다. 종료 전이면 발생 시각 10초 후까지입니다. 시각은 모두 엔진 기준 epoch ms이고 끝 시각은 포함하지 않습니다.

```json
"clip": {
  "start_at": 1800000000000, "end_at": 1800000060000, "status": "ready",
  "segments": [{"start_at": 1800000000000, "end_at": 1800000020000}, {"start_at": 1800000025000, "end_at": 1800000060000}],
  "gaps": [{"start_at": 1800000020000, "end_at": 1800000025000}],
  "url": null
}
```

| `status` | 조건 |
|---|---|
| `recording` | 재생 범위의 끝이 아직 미래 |
| `ready` | 재생할 녹화가 일부라도 있음 |
| `unavailable` | 녹화가 없고 보관 기간(5일) 안 |
| `expired` | 녹화가 없고 재생 범위 전체가 보관 기간 밖 |
| `error` | 녹화 조회 실패(영상 서버 꺼짐, 연결 끊김 등). 녹화가 있는지 알 수 없음 |

- `segments`는 한 번에 이어서 재생할 수 있는 구간입니다. 송출이 다시 시작되면 시각이 이어져도 나뉘며, 이때 `gaps`는 비어 있을 수 있습니다. 합쳐서 요청하면 MediaMTX가 첫 구간만 보냅니다.
- `gaps`는 녹화가 없는 시간입니다. `segments`와 `gaps`는 `ready`일 때만 채웁니다.
- 끝부분이 아직 녹화에 반영되지 않았으면 0.5초 간격으로 다시 확인하고, 재생 범위가 끝난 뒤 2초가 되면 멈춥니다. 그래서 종료 직후의 응답은 2초 남짓 늦을 수 있습니다.
- 영상 서버에 1초 안에 연결되지 않으면 `error`로 응답합니다. 재생 범위와 나머지 이벤트 정보는 그대로 나옵니다.
- `url`은 S3 보관(#281) 전까지 null입니다.

### L-02 쿼리

| 쿼리 | 값 |
|---|---|
| `label` | PERSON, FALSE_POSITIVE, none(라벨 없음) 중 하나. 생략하면 라벨이 있는 이벤트만 |
| `camera_id` (반복), `false_positive_type` (반복) | 카메라, 오탐 종류 |
| `from`, `to` | started_at 범위(epoch ms, 양 끝 포함) |
| `cursor`, `size` | E-01과 같음. 기본 20, 최대 100 |

로그인(3.27) 전에는 `labeled_by`가 null이고 권한 확인(403)이 없습니다. 근거 프레임의 S3 `training/` 복사는 후속 작업입니다.

### S-01 알림 규칙

- data는 API 4장 그대로입니다. `event.created`(첫 저장) = event_id, camera_id, type, track_id, started_at, updated_at, priority, review_status. `event.updated`(update·end·engine_offline 종료, 관제 라벨 저장·삭제, 출동 배치·완료) = event_id, updated_at, priority. `event.reviewed`(출동 확정·출동 안 함) = event_id, review_status, dispatch_id, updated_at. `dispatch.sent` = dispatch_id, event_ids, status, assignee, assignee_name, sent_at. `dispatch.completed` = dispatch_id, event_ids, status, assignee, assignee_name, completed_at. `camera.status` = camera_id, status, last_frame_ts. `ping`은 30초마다 `data: {}`
- 저장 트랜잭션이 커밋된 뒤 알립니다. 알림을 받고 E-01을 조회하면 그 값이 보입니다.
- SSE id는 백엔드 시작 시각(epoch ms)부터 1씩 늘어납니다. 최근 1000건을 메모리 버퍼에 두고, `Last-Event-ID`로 재연결하면 그 다음 것부터 다시 보냅니다. 버퍼 밖(오래 끊김·백엔드 재시작)이면 다시 보내지 않고 새 메시지부터 보냅니다.
- `camera.status`는 status를 받을 때마다 보내지만, 버퍼(재전송 대상)에는 카메라 state가 바뀐 것만 id를 붙여 넣습니다. state가 같은 status와 ping은 id 없이 보냅니다.
- `camera_id`를 반복 쿼리로 주면 그 카메라의 알림만 받습니다.
- 모르는 열거값이 있는 MQTT 메시지는 저장만 하고 알리지 않습니다(E-01에는 나옴).
- 구독자 큐는 100건입니다. 넘치면 그 연결만 끊고, 브라우저 EventSource가 `Last-Event-ID`로 다시 붙어 버퍼에서 이어 받습니다. 10초 안에 보내지 못하는 연결도 끊습니다.
- 서버를 끄면 열린 SSE 연결을 먼저 닫고 종료합니다(남은 detections 저장이 빠지지 않음).

### 출동 배치 규칙 (D-01·D-04)

- 출동 1건에 출동 요원 1명. 미완료(PROCESSING·SENT) 출동이 없는 RESPONDER 중 배치 이력이 없는 요원 → 가장 오래 전에 배치된 요원 순으로 고릅니다. 출동은 확정이 빠른 순으로 배치합니다.
- 빈 요원이 없으면 `PENDING`·`assignee` null로 두고, 요원이 완료하거나 다음 확정이 있을 때 다시 배치합니다. 백엔드를 켤 때도 한 번 배치합니다.
- 배치는 트랜잭션 advisory lock으로 한 번에 하나씩만 돌아 같은 요원이 두 출동에 배치되지 않습니다. 확정·출동 안 함은 고른 이벤트 행을 잠그고 한 트랜잭션에서 처리합니다.
- 푸시(P-01)가 아직 없어 배치와 동시에 `SENT`·`sent_at`을 기록하고 SSE `dispatch.sent`만 보냅니다(`PROCESSING`은 푸시를 붙일 때 사용). 인상착의 호출(VLM)도 아직 없어 `appearance_status`는 null입니다.
- 판단은 한 번만 합니다(화면설계서 W-03 "판단 완료 후에는 변경할 수 없습니다"). 출동 안 함 → 출동(D-01), 출동 → 출동 안 함(D-02) 모두 409 `ALREADY_REVIEWED`이고 아무것도 저장하지 않습니다.
- `reviewed_by`·`assignee`는 user_id이고, 화면 표시용 이름은 `reviewed_by_name`·`assignee_name`입니다(D-01·D-02 응답, E-02 `review`·`dispatch`, `dispatch.sent`·`dispatch.completed`). 계정이 없거나 배치 전이면 null
- S-01 인증·역할 필터(#272) 전이라 `dispatch.*`는 모든 구독자에게 갑니다.

### 웹 재연결 절차 (S-01)

1. EventSource가 끊기면 브라우저가 `Last-Event-ID`를 붙여 자동으로 다시 연결합니다.
2. 다시 연결되면 마지막으로 받은 이벤트의 `updated_at`(없으면 목록을 받은 시각)으로 `GET /events?updated_since={값}`을 `next_cursor`가 null이 될 때까지 조회해 event_id로 합칩니다. 같은 밀리초 경계를 포함하므로 중복은 event_id로 덮어씁니다.
3. `GET /cameras`로 카메라 상태·마지막 프레임 시각을 다시 맞춥니다.
4. 버퍼 밖이었는지는 알려 주지 않으므로(1차) 재연결마다 2·3을 합니다.

### S-02 규칙

- MQTT detections를 받는 즉시(DB 저장과 별개로) 카메라별 최신 값만 남기고 `LIVE_DETECTIONS_INTERVAL_MS`(기본 200ms)마다 바뀐 카메라만 보냅니다.
- data = camera_id, ts, objects[]: {track_id, bbox}. conf는 보내지 않습니다. objects가 빈 목록이면 그대로 보냅니다(웹이 박스를 지움).
- id·`Last-Event-ID` 재전송은 없습니다. 연결 직후 카메라별 마지막 값을 한 번 보냅니다. `camera_id` 반복 쿼리로 거릅니다.
- 엔진 status가 offline이 되면 그 카메라의 마지막 값을 objects 빈 목록으로 바꿔 보냅니다(ts는 마지막 검출 ts). 꺼진 카메라의 예전 박스가 연결 중인 화면과 새로 연결한 화면에 남지 않습니다.

### 오류 본문

모든 오류는 `{"error":{"code":"...","message":"..."}}`입니다. 충돌 대상처럼 추가 정보가 있으면 `error.details`에 담습니다(D-01·D-02 409, 404). 잘못된 쿼리 400 `INVALID_PARAMETER`, 없는 경로 404 `NOT_FOUND`, 허용하지 않는 메서드 405 `METHOD_NOT_ALLOWED`, 처리되지 않은 오류 500 `INTERNAL_ERROR`(내용은 로그에만)입니다.

### 확인 (Git Bash)

```bash
curl -N http://127.0.0.1:8000/api/v1/stream                                   # 창 1: 알림 대기
# 창 2(PowerShell): publish_samples.ps1 -Scenario status, -Scenario intrusion
curl -N -H "Last-Event-ID: <받은 id>" http://127.0.0.1:8000/api/v1/stream    # 그 다음부터 재전송
curl -s "http://127.0.0.1:8000/api/v1/events?size=5&include_total=true"
curl -s "http://127.0.0.1:8000/api/v1/events?review_status=WAITING&sort=priority"
curl -s -i "http://127.0.0.1:8000/api/v1/events?size=0"                       # 400
curl -s http://127.0.0.1:8000/api/v1/cameras
curl -N "http://127.0.0.1:8000/api/v1/stream/detections?camera_id=cam1"       # -Scenario basic
```

웹 연결 확인은 `web/.env.local`에 `VITE_ENABLE_MOCK=false`, `API_PROXY_TARGET=http://127.0.0.1:8000`을 두고 `npm run dev`로 띄웁니다. Windows에서 `localhost`가 `::1`로 풀리면 127.0.0.1에만 열린 백엔드에 붙지 못하므로 프록시 대상은 `127.0.0.1`로 씁니다.
