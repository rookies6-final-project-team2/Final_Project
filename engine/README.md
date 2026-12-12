# engine

AI 엔진: GStreamer RTSP 수신, 프레임별 타임스탬프 추출 → 사람 탐지·추적(예정), ROI 판정, MQTT 발행

## 현재 상태 (`develop`)

- RTSP 수신 + 프레임별 PTS / NTP 절대시각 추출 + 자동 재연결까지 구현
- 탐지 어댑터는 `main(on_frame=소비자)` 또는 `CameraReceiver(cam_id, url, on_frame=소비자)`로 연결한다. 소비자는 디코딩한 프레임마다 `ReceivedFrame` 하나를 받는다.
- `bgr`는 보관 가능한 원본 크기 `uint8[height,width,3]` 복사본이다. `camera_id`, `width`, `height`, `recv_ts`와 함께 전달한다. 시각은 UTC Unix 밀리초이며, RTCP SR 기준 시각이 있으면 `ts_source="ntp"`, 없으면 `ts_source="recv"`와 `ts=recv_ts`를 사용한다.
- 소비자는 카메라별 스트리밍 스레드에서 동기 호출된다. 시간이 오래 걸리는 추론은 소비자에서 작업 큐로 넘긴다. `PRINT_EVERY`는 로그 주기에만 적용된다.
- MQTT 발행 모듈(3.6)과 판정 규칙 모듈(침입·배회·쓰러짐)이 있다. 수신 → 탐지 → 판정 → 발행을 프레임 루프에 연결하는 작업은 12/15 엔진 연동에서 한다. 아래 "MQTT 발행" 참고
- 프레임 키는 `(camera_id, engine_run_id, frame_seq)`다. 실행 ID(UUID)는 한 엔진 프로세스의 모든 카메라가 공유한다. 번호는 카메라별로 0부터 시작하고 RTSP 재연결 후에도 이어진다. 엔진 프로세스를 재시작하면 실행 ID가 바뀌고 번호도 0부터 다시 시작한다.

## 구조

```
engine/
├─ Dockerfile           # Ubuntu 24.04 + GStreamer 1.24 + Python(gi) + numpy
├─ .dockerignore
├─ app/
│  ├─ rtsp_receiver.py  # 수신 파이프라인, 타임스탬프 추출, 재연결
│  ├─ rules/            # 판정 규칙 모듈 (docs/interface/rule_module.md)
│  ├─ mqtt_messages.py  # MQTT 메시지 만들기 (detections · events · status · offline)
│  ├─ mqtt_publisher.py # MQTT 발행기 (카메라당 연결 1개, LWT, 끊김 시 events 큐)
│  └─ publish_demo.py   # samples 로 발행기를 돌려 보는 데모 (통합 확인용)
├─ tests/               # pytest (engine/ 에서 python -m pytest tests -q)
├─ tools/
│  └─ fall_video_check.py # 쓰러짐 규칙 영상 확인 (PC 전용, ultralytics·opencv 필요)
└─ validation/          # 영상·실물 확인 결과 기록
```

## 실행 방법

저장소 루트에서:
```powershell
docker compose up mediamtx gst-engine
```
로그에 `[frame 30] 1280x720 pts_s=... ntp=... delay_ms=...` 가 찍히면 정상. 각 값의 의미는 [`infra/README.md`](../infra/README.md)의 "수신 파이프라인" 참고.

코드를 고친 뒤 확인할 때는 다시 빌드:
```powershell
docker compose up --build gst-engine
```

## 환경변수

| 이름 | 기본값 | 설명 |
|---|---|---|
| `RTSP_URL` | `rtsp://mediamtx:8554/cam1` | 수신할 RTSP 주소. 실제 카메라는 `.env`에서만 교체 (계정 정보 커밋 금지) |
| `RTSP_LATENCY_MS` | `200` | 지터버퍼 최대 대기(ms) |
| `PRINT_EVERY` | `30` | N 프레임마다 로그 1줄 |

MQTT 발행 환경변수는 아래 "MQTT 발행"의 표에 있다.

## MQTT 발행 (WBS 3.6)

기준: MQTT 메시지 규격서 v0.9 보완 2.1 · 2.2 · 3.1~3.3 · 4.1 · 4.2, `docs/interface/samples/`

### 동작

| 항목 | 내용 |
|---|---|
| 연결 | 카메라 1대 = MQTT 연결 1개. client_id `engine-{camera_id}`. 한 프로세스에서 cam1 · cam2를 처리해도 `MqttPublisher`를 카메라마다 하나씩 만든다 (LWT가 연결당 1개라서) |
| LWT | 접속 전에 `cctv/{camera_id}/status`에 offline(QoS 1, retain)을 등록. 비정상 종료 시 브로커가 대신 발행 |
| detections | QoS 0. 끊겨 있으면 버림 |
| events | QoS 1. 끊긴 동안 메모리 큐(최대 1000건, 넘치면 오래된 것부터 버림) → 다시 붙으면 순서대로 발행 |
| status | QoS 1, retain. 최신 1건만 보관 → 다시 붙으면 발행. 5초 주기 호출은 엔진 루프가 맡음 |
| 재접속 | paho 네트워크 스레드가 3초 간격으로 함. `publish_*`는 막히지 않아 프레임 스레드에서 바로 불러도 됨 |
| 정상 종료 | `close()`가 offline을 직접 발행하고 확인을 받은 뒤 끊음. 그 전에 진행 중 이벤트를 `close_all`(engine_stop)로 end해서 넘겨야 함 |
| 끔 | `MQTT_ENABLED=false`면 발행하지 않음. `EVENT_LOG_PATH`가 있으면 events를 JSON Lines로 기록(켜져 있어도 함께 기록) |

### 환경변수

루트 `.env`의 `MQTT_*`는 backend가 쓰므로, 엔진 값은 `.env`에 `ENGINE_MQTT_*`로 적는다. `compose.yaml`의 gst-engine이 컨테이너 안 이름(오른쪽)으로 넘긴다.

| `.env` 이름 | 컨테이너 안 이름 | 기본값 | 설명 |
|---|---|---|---|
| `ENGINE_MQTT_ENABLED` | `MQTT_ENABLED` | `true` | false면 발행 안 함 |
| `ENGINE_MQTT_HOST` | `MQTT_HOST` | `mosquitto` | 브로커 주소. AWS는 터널 안 `10.8.0.1` |
| `ENGINE_MQTT_PORT` | `MQTT_PORT` | `1883` | AWS는 `8883` |
| `ENGINE_MQTT_CA_PATH` | `MQTT_CA_PATH` | (비움) | 값이 있으면 TLS. 팀 자체 CA를 `infra/certs/ca.crt`에 두고 `/certs/ca.crt`로 적음(커밋하지 않음) |
| `ENGINE_MQTT_USERNAME_CAM1` · `_CAM2` | `MQTT_USERNAME_CAM1` · `_CAM2` | (비움) | 카메라별 계정(`engine-cam1` · `engine-cam2`). 비우면 익명(로컬) |
| `ENGINE_MQTT_PASSWORD_CAM1` · `_CAM2` | `MQTT_PASSWORD_CAM1` · `_CAM2` | (비움) | 비밀번호는 `.env`에만 |
| `EVENT_LOG_PATH` | `EVENT_LOG_PATH` | (비움) | events 기록 파일(컨테이너 안 경로) |
| `APP_VERSION` | `ENGINE_VERSION` | `develop` | status의 `engine_version` |

### 엔진 루프에 붙이는 방법 (12/15 연동용)

```python
from mqtt_messages import build_detections, build_event, build_status, snapshot_ref
from mqtt_publisher import MqttPublisher

pub = MqttPublisher("cam1")      # 환경변수에서 설정을 읽음
pub.start()                      # 브로커가 없어도 바로 돌아옴

# 프레임마다: 규칙 모듈 출력(out = RuleEngine.process(frame_input))으로
pub.publish_detections(build_detections(camera_id=..., engine_run_id=..., frame_seq=..., ts=..., ts_source=...,
                                        recv_ts=..., infer_ms=..., width=..., height=..., model=..., objects=out["objects"]))
for ev in out["events"]:
    start = ev["state"] == "start"
    pub.publish_event(build_event(ev, config_source="file", config_version=1,
                                  snapshot=snapshot_ref("cam1", ev["event_id"], ev["started_at"]) if start else None,
                                  frame_objects=out["objects"] if start else None))
# 5초마다: pub.publish_status(build_status(...))
# 종료: close_all() 결과를 publish_event 로 보낸 뒤 pub.close()
```

컨테이너는 `app/` 내용이 `/app`에 바로 복사되므로 `from mqtt_publisher import …`, 테스트·호스트 실행은 `from app.mqtt_publisher import …`로 import한다(두 모듈 안에서는 둘 다 시도함).

### 확인 방법

단위 테스트 (paho · 브로커 없이, `engine/`에서):
```bash
python -m pytest tests -q
```
Windows에서는 `pip install pytest tzdata`가 먼저 필요하다(판정 규칙의 `Asia/Seoul` 시간대).

로컬 브로커 통합 확인 (Git Bash, 호스트 Python에 `pip install "paho-mqtt==1.6.1"`):
```bash
docker compose up -d mosquitto                      # 저장소 루트
cd engine
MQTT_HOST=localhost PYTHONUTF8=1 python -m app.publish_demo --seconds 18      # 정상 발행 후 offline
MQTT_HOST=localhost PYTHONUTF8=1 python -m app.publish_demo --crash-after 8   # LWT 확인
docker compose exec -T mosquitto mosquitto_sub -h localhost -t 'cctv/#' -v    # 다른 터미널에서 구독
```
데모가 도는 중에 `docker compose stop mosquitto; sleep 10; docker compose start mosquitto`를 하면 끊긴 동안의 events가 재접속 후 순서대로 발행된다(`접속됨, 쌓인 events N건 발행`). backend 구독기를 함께 띄우면 DB events 테이블로 저장까지 확인할 수 있다(backend README).

AWS 브로커(WireGuard 터널 안, TLS):
```bash
MQTT_HOST=10.8.0.1 MQTT_PORT=8883 MQTT_CA_PATH=../infra/certs/ca.crt \
MQTT_USERNAME_CAM1=engine-cam1 MQTT_PASSWORD_CAM1='비밀번호' PYTHONUTF8=1 \
python -m app.publish_demo --seconds 20
```

| 로그 | 뜻 |
|---|---|
| `접속 시작 … tls=on` | CA 경로가 있어 TLS로 접속 시도 |
| `[warn] 접속 거부 rc=5` | 계정 · 비밀번호 오류 |
| `[warn] 접속 실패 …` | 주소 · 터널 · CA 인증서 문제 (TCP · TLS 단계) |
| `[warn] 접속 끊김 rc=7` | 브로커가 끊음 (브로커 재시작, TLS 포트에 TLS 없이 접속 등) |

## 쓰러짐 규칙 영상 확인 (PC 전용)

`tools/fall_video_check.py`는 영상 파일을 탐지 어댑터(`app/detection_adapter.py`)로 탐지·추적한 뒤 `RuleEngine`에 넣어 쓰러짐 이벤트와 프레임별 bbox 비율(픽셀 기준)을 기록한다. **ultralytics·opencv가 필요한 PC 전용 도구**라 컨테이너 이미지에는 들어가지 않는다. 가중치는 탐지 어댑터와 같이 `MODEL_PATH` 환경변수로 받는다.

```bash
cd engine
py -3.12 -m pip install -r requirements.txt opencv-python pytest tzdata   # 처음 한 번
export MODEL_PATH="/c/path/to/yolo26s-person-v3.pt"              # 가중치 경로 (커밋 금지)
py -3.12 tools/fall_video_check.py --video "/d/fall/01.mp4" --out-dir "$HOME/fall_check" --lying 12.0-25.5 --annotate
```

| 인자 | 뜻 |
|---|---|
| `--video` | 영상 파일 경로 (필수) |
| `--out-dir` | 결과 폴더 (필수, 저장소 밖 권장). `{영상}_events.jsonl`, `{영상}_ratios.csv`, `{영상}_summary.md`, `--annotate` 시 `{영상}_annotated.mp4` |
| `--config` | ROI 설정 (기본 `docs/interface/samples/roi_cam1.json`) |
| `--lying` | 실제로 누워 있는 구간(초, 쉼표로 여러 개). 누운·서 있는 구간별 비율 분포, 누운 시각 → start 지연, 누운 구간 안 흔들림(기준 미만) 횟수를 요약 |
| `--target-fps` | 이 fps로 프레임을 건너뛰어 처리 (실제 카메라 fps 흉내) |

- ts는 영상 시작을 0ms로 한 프레임 시각(`frame_index × 1000 / fps`)이다.
- 영상·가중치·출력 파일은 커밋하지 않는다. 요약(`_summary.md`)만 `validation/`의 결과 문서에 옮겨 적는다.

## 의존성 설치

- 모든 의존성은 `Dockerfile`에서 apt로 설치 (GStreamer 플러그인, `python3-gi`, `python3-numpy`, `python3-paho-mqtt` 1.6.1)
- GStreamer Python 바인딩(`gi`)은 pip 설치가 까다로워 **컨테이너 안에서 개발·실행하는 것을 기본**으로 함
- YOLO 등 pip 패키지를 추가하게 되면 이 폴더에 `requirements.txt`를 만들고 `Dockerfile`에서 설치
- GPU 추론을 붙일 때는 베이스 이미지를 `nvidia/cuda:*-runtime-ubuntu24.04` 계열로 바꾸고 compose에 GPU 설정 추가 (infra와 함께 진행)

## 이미지

- 이름: `{DOCKERHUB_USER}/rookies6-engine:{APP_VERSION}` (규칙은 루트 `CONVENTION.md`)
- 개발 중 공유는 `develop` 태그, 릴리스 이미지는 릴리스 담당자가 올림
