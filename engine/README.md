# engine

GStreamer로 RTSP 영상을 수신해 사람을 탐지·추적하고, 카메라별 ROI 규칙으로 이벤트를 판정해 MQTT로 발행한다.

## 현재 상태

- RTSP 수신 + 프레임별 PTS / NTP 절대시각 추출 + 자동 재연결까지 구현
- 수신 → 탐지(`DetectionAdapter`) → 판정(`RuleEngine`) → MQTT 발행이 연결되어 있다. 컨테이너 기본 실행은 `engine_main.py`(아래 "연동 구조")
- 카메라별 MQTT 설정을 수신해 재시작 없이 규칙을 교체한다. **시연 전에는 [시연 ROI 전환 절차](#시연-roi-전환-절차)를 먼저 확인한다.**
- 수신부는 `main(on_frame=소비자, on_tick=1초 훅)` 또는 `CameraReceiver(cam_id, url, on_frame=소비자)`로 쓴다. 소비자는 디코딩한 프레임마다 `ReceivedFrame` 하나를 받는다.
- `bgr`는 보관 가능한 원본 크기 `uint8[height,width,3]` 복사본이다. `camera_id`, `width`, `height`, `recv_ts`와 함께 전달한다. 시각은 UTC Unix 밀리초이며, RTCP SR 기준 시각이 있으면 `ts_source="ntp"`, 없으면 `ts_source="recv"`와 `ts=recv_ts`를 사용한다.
- 소비자는 카메라별 스트리밍 스레드에서 동기 호출된다. 시간이 오래 걸리는 추론은 소비자에서 작업 스레드로 넘긴다(엔진은 `pipeline.py`가 그렇게 함). `PRINT_EVERY`는 로그 주기에만 적용된다.
- 프레임 키는 `(camera_id, engine_run_id, frame_seq)`다. 실행 ID(UUID)는 한 엔진 프로세스의 모든 카메라가 공유한다. 번호는 카메라별로 0부터 시작하고 RTSP 재연결 후에도 이어진다. 엔진 프로세스를 재시작하면 실행 ID가 바뀌고 번호도 0부터 다시 시작한다.

## 구조

```
engine/
├─ Dockerfile           # Ubuntu 24.04 + GStreamer 1.24 + Python(gi) + numpy
├─ .dockerignore
├─ app/
│  ├─ engine_main.py    # 진입점(Dockerfile CMD): 카메라별 파이프라인 생성, 수신 실행, 정상 종료
│  ├─ pipeline.py       # 카메라별 프레임 처리, ROI 설정 교체·복귀, status
│  ├─ roi_config.py     # 파일·MQTT 설정 검증, 규칙 기본값과 파일 호환 처리
│  ├─ rtsp_receiver.py  # 수신 파이프라인, 타임스탬프 추출, 재연결
│  ├─ detection_adapter.py # 사람 탐지·추적 → FrameInput (MODEL_PATH 가중치)
│  ├─ rules/            # 판정 규칙 모듈 (docs/interface/rule_module.md)
│  ├─ mqtt_messages.py  # MQTT 메시지 만들기 (detections · events · status · offline)
│  ├─ mqtt_publisher.py # 카메라별 연결 1개로 MQTT 발행, LWT 등록, ROI 설정 구독
│  ├─ snapshot_store.py # 근거 프레임 JPEG 저장 (SNAPSHOT_DIR)
│  └─ publish_demo.py   # samples 로 발행기를 돌려 보는 데모 (통합 확인용)
├─ tests/               # pytest (engine/ 에서 python -m pytest tests -q)
├─ tools/
│  └─ fall_video_check.py # 쓰러짐 규칙 영상 확인 (PC 전용, ultralytics·opencv 필요)
└─ validation/          # 영상·실물 확인 결과 기록
```

## 실행 방법

가중치 파일이 필요하다. `.env`의 `MODEL_HOST_PATH`에 PC의 `.pt` 경로를 적는다(기본 `./engine/app/weight/yolo26s-person-v4.pt`, 커밋 금지). 파일이 없으면 docker가 그 자리에 빈 폴더를 만들어 마운트하고, 엔진은 `[error] 엔진 시작 실패: ... 가중치 파일이 없음` 로그를 남기고 종료 코드 1로 끝난다.

저장소 루트에서 (Git Bash):
```bash
docker compose up -d mediamtx mosquitto
docker compose up -d --build gst-engine     # 코드를 고친 뒤에는 --build
docker compose logs -f gst-engine
```
로그에서 `ROI 설정 ...`, `모델 로드 ...`, `[frame 30] 1280x720 pts_s=... ntp=... delay_ms=...`, `[cam1][mqtt] 접속됨`을 확인한다. 접속 후 실제 적용된 ROI는 `cctv/cam1/status`의 `config_source`와 `config_version`으로 확인한다. 수신 지표는 [`infra/README.md`](../infra/README.md)의 "수신 파이프라인" 참고.

Windows Git Bash에서 `/config/...` 같은 컨테이너 경로를 명령 앞 환경변수로 넘기면 Git Bash가 `C:/Program Files/Git/config/...`로 바꿔 버린다(이 경우 로그에 ROI 설정 오류가 나오고 `config_source: "none"`). `.env`에 적으면 문제없고, 명령에서 넘길 때는 앞에 `MSYS_NO_PATHCONV=1 MSYS2_ENV_CONV_EXCL='*'`를 붙인다.
```bash
MSYS_NO_PATHCONV=1 MSYS2_ENV_CONV_EXCL='*' MODEL_HOST_PATH=./model/runs/detect/daynight_v3_960/weights/best.pt \
ROI_CONFIG_PATH=/config/roi/roi_cam1_demo.json docker compose up -d --build gst-engine
```

수신만 확인할 때(모델 없이):
```bash
docker compose run --rm gst-engine python3 /app/rtsp_receiver.py
```

정상 종료는 `docker compose stop gst-engine`. 진행 중 이벤트를 `engine_stop`으로 end한 뒤 status offline을 보내고 끊는다(compose `stop_grace_period: 20s`).

## 환경변수

| 이름 | 기본값 | 설명 |
|---|---|---|
| `RTSP_URL` | `rtsp://mediamtx:8554/cam1` | 수신할 RTSP 주소. 실제 카메라는 `.env`에서만 교체 (계정 정보 커밋 금지) |
| `RTSP_LATENCY_MS` | `200` | 지터버퍼 최대 대기(ms) |
| `PRINT_EVERY` | `30` | N 프레임마다 로그 1줄 |
| `MODEL_PATH` | compose: `/models/yolo26s-person-v4.pt` | 컨테이너 안 가중치 경로. 호스트 파일은 `.env`의 `MODEL_HOST_PATH` |
| `DETECTION_CONF` | `0.10` | YOLO 탐지 최소 신뢰도. 0~1 범위의 숫자 |
| `DETECTION_CONF_OVERRIDES` | `{}` | 카메라 ID를 키로, 0~1 범위의 숫자를 값으로 갖는 JSON 객체 |
| `ROI_CONFIG_PATH` | compose: `/config/roi/roi_cam1.json` | cam1 ROI 설정 파일(규격서 3.4). compose가 `docs/interface/samples`를 `/config/roi`에 읽기 전용으로 마운트. 낮 시험은 `/config/roi/roi_cam1_demo.json`, 시연 영상(`compose.demo.yaml`)은 `/config/roi/roi_cam1_trespass03.json` |
| `RTSP_URL_CAM2` ~ `RTSP_URL_CAM8` | (비움) | cam2~cam8 주소(선택). 값이 있는 카메라만 번호 순으로 수신하고, 중간 번호가 비어도 건너뛴다(예: CAM2 없이 CAM3만 → cam1 · cam3). 교육장 카메라는 cam3(출입구) · cam4(실내) |
| `ROI_CONFIG_PATH_CAM2` ~ `_CAM8` | (비움) | 카메라별 초기 파일. 비우면 유효한 MQTT 설정을 받기 전까지 판정 없이 detections · status만 발행 |
| `SNAPSHOT_DIR` | compose: `/snapshots` | 근거 프레임 저장 폴더. 이벤트 start 프레임을 `{camera_id}/{event_id}.jpg`(JPEG 품질 90)로 저장. 비우면 저장하지 않고 snapshot null. 로컬 compose는 `snapshots` 볼륨을 backend와 같이 씀(`.env`의 `ENGINE_SNAPSHOT_DIR`) |

MQTT 발행과 구독은 아래 환경변수 표의 연결 설정을 공유한다.

### 카메라별 탐지 최소 신뢰도

엔진은 어댑터를 생성할 때 환경변수를 읽는다. 카메라별 값이 공통값보다 우선하며 빈 값은 기본값을 사용한다.
데이터 수집 중에는 전 카메라에서 0.10을 유지한다. 다음은 cam1만 0.20으로 바꿔 검증하는 예다.

```dotenv
DETECTION_CONF=0.10
DETECTION_CONF_OVERRIDES='{"cam1":0.20}'
```

변경한 환경변수를 엔진 프로세스에 전달해 다시 시작하고 카메라별 모델 로드 로그의 `conf`를 확인한다.
잘못된 JSON, 카메라 ID 또는 임계값이 있으면 엔진 시작에 실패한다.
`tools/measure_model_resources.py`도 같은 설정을 읽고 시나리오별 실제 값을 결과 JSON의 `conf_by_camera`와 보고서에 기록한다.

- `DETECTION_CONF`는 YOLO가 ByteTrack에 넘길 박스를 걸러낸다. 값을 올리면 화면에 표시되는 박스와 추적 ID가 달라질 수 있다.
  기본 ByteTrack은 신뢰도 0.10 초과 0.25 미만인 박스를 기존 트랙과 연결할 때 쓴다.
  탐지 기준을 0.25 이상으로 올리면 이 구간의 박스가 모두 빠진다. 새 트랙을 시작하는 기준은 0.25이므로
  탐지 기준을 낮춰도 새 ID가 늘지 않을 수 있다.
- `common.min_conf`는 추적 ID가 있는 객체 중 이벤트 판정에 사용할 대상을 고른다. 이 값만 올리면
  화면 박스와 추적 ID는 유지되지만, 판정에서 빠진 시간이 `track_lost_ms`를 넘으면 이벤트 후보가 사라질 수 있다.

15fps에서 같은 박스의 신뢰도를 0.90에서 0.15로 낮췄다가 복원한 합성 입력 시험에서는
탐지 기준 0.20과 0.25 모두 3프레임 뒤에는 기존 ID가 복원됐고 35프레임 뒤에는 새 ID가 붙었다.
카메라별 기준을 정할 때는 실제 영상에서 ID 유지와 이벤트 누락을 함께 확인한다.

파일 로드·복귀와 MQTT 적용 시 카메라의 실제 탐지 기준이 `common.min_conf`보다 높으면 `[warn] CONF=...`를 남긴다.
이미 탐지에서 제외한 객체는 판정 단계에서 복원할 수 없다. 경고만 남기며 두 값을 자동 조정하지 않는다.
수집 중에는 `DETECTION_CONF`와 백엔드 `ROI_MIN_CONF`를 모두 `0.10`으로, 두 예외 설정을 `{}`로 유지한다.

## MQTT 발행과 ROI 구독

MQTT 메시지 규격서 2.1 · 2.2 · 3.1~3.4 · 4.1 · 4.2절과 [메시지 예시](../docs/interface/samples/)를 따른다.

### 동작

| 항목 | 내용 |
|---|---|
| 연결 | 카메라 1대 = MQTT 연결 1개. client_id `engine-{camera_id}`. 한 프로세스에서 cam1 · cam2를 처리해도 `MqttPublisher`를 카메라마다 하나씩 만든다 (LWT가 연결당 1개라서) |
| LWT | 접속 전에 `cctv/{camera_id}/status`에 offline(QoS 1, retain)을 등록. 비정상 종료 시 브로커가 대신 발행 |
| detections | QoS 0. 끊겨 있으면 버림 |
| events | QoS 1. 끊긴 동안 메모리 큐(최대 1000건, 넘치면 오래된 것부터 버림) → 다시 붙으면 순서대로 발행 |
| status | `cctv/{camera_id}/status`에 QoS 1, retain. 최신 1건만 보관하고 재접속 시 다시 발행 |
| config/roi | 최초 접속과 재접속 성공 시 `cctv/{camera_id}/config/roi`만 QoS 1로 구독. 백엔드는 카메라별 전체 설정을 QoS 1, retain으로 발행 |
| 재접속 | paho 네트워크 스레드가 3초 간격으로 함. `publish_*`는 막히지 않아 프레임 스레드에서 바로 불러도 됨 |
| 정상 종료 | `close()`가 offline을 직접 발행하고 확인을 받은 뒤 끊음. 그 전에 진행 중 이벤트를 `close_all`(engine_stop)로 end해서 넘겨야 함 |
| 끔 | `MQTT_ENABLED=false`면 발행·구독 모두 중지. `EVENT_LOG_PATH`가 있으면 events를 JSON Lines로 기록(켜져 있어도 함께 기록) |

### 환경변수

루트 `.env`의 `MQTT_*`는 backend가 쓰므로, 엔진 값은 `.env`에 `ENGINE_MQTT_*`로 적는다. `compose.yaml`의 gst-engine이 컨테이너 안 이름(오른쪽)으로 넘긴다.

| `.env` 이름 | 컨테이너 안 이름 | 기본값 | 설명 |
|---|---|---|---|
| `ENGINE_MQTT_ENABLED` | `MQTT_ENABLED` | `true` | false면 브로커에 연결하지 않음 |
| `ENGINE_MQTT_HOST` | `MQTT_HOST` | `mosquitto` | 브로커 주소. AWS는 터널 안 `10.8.0.1` |
| `ENGINE_MQTT_PORT` | `MQTT_PORT` | `1883` | AWS는 `8883` |
| `ENGINE_MQTT_CA_PATH` | `MQTT_CA_PATH` | (비움) | 값이 있으면 TLS. 팀 자체 CA를 `infra/certs/ca.crt`에 두고 `/certs/ca.crt`로 적음(커밋하지 않음) |
| `ENGINE_MQTT_USERNAME_CAM1` ~ `_CAM4` | `MQTT_USERNAME_CAM1` ~ `_CAM4` | (비움) | 카메라별 계정(`engine-cam1` ~ `engine-cam4`). 비우면 익명(로컬) |
| `ENGINE_MQTT_PASSWORD_CAM1` ~ `_CAM4` | `MQTT_PASSWORD_CAM1` ~ `_CAM4` | (비움) | 비밀번호는 `.env`에만 |
| `EVENT_LOG_PATH` | `EVENT_LOG_PATH` | (비움) | events 기록 파일(컨테이너 안 경로) |
| `APP_VERSION` | `ENGINE_VERSION` | `develop` | status의 `engine_version` |

### 연동 구조 (`engine_main.py` · `pipeline.py`)

| 스레드 | 하는 일 |
|---|---|
| GLib 메인 (1개) | 종료 신호, 재연결 타이머, 1초 watchdog → 정체 검사 + `on_tick`(status) |
| GStreamer 스트리밍 (카메라당) | appsink 콜백 → `CameraPipeline.submit()`: 최신 프레임 1칸에 넣고 바로 반환 |
| 작업 (카메라당) | 처리 중인 프레임을 끝낸 뒤 대기 중인 설정을 수신 순서대로 적용하고 최신 프레임을 탐지·판정·발행. 영상이 멈춰도 설정 처리 가능 |
| paho 네트워크 (카메라당) | 접속·재접속, 쌓인 events 발행, ROI 재구독. 원본 payload를 `submit_roi_config()`로 별도 큐에 전달 |

- 추론을 appsink 콜백 안에서 하지 않는 이유: 콜백이 스트리밍 스레드를 막으면 appsink 큐에는 늘 1개 이하라 `drop=true`가 동작하지 않고, 위쪽(지터버퍼 · TCP)에 패킷이 쌓여 지연이 계속 늘어난다.
- 카메라마다 모델을 따로 로드한다(카메라별 추적기). 어댑터 · RuleEngine은 그 카메라의 작업 스레드만 쓴다.
- 모델 공유 · 추론 직렬화(12/15 결정): **현재 구조 유지**. 카메라마다 `DetectionAdapter`(YOLO 모델 · ByteTrack)를 따로 두고, 카메라별 작업 스레드가 잠금 없이 같은 GPU에서 동시에 추론한다
  - 근거: 팀 GPU 서버 RTX 4060 Ti, 시연 구성(cam1 · cam2 동시)에서 둘 다 `fps_infer` 15.0(송출 15fps 전 프레임), `infer_ms_avg` 11.1 · 14.6ms, 엔진 VRAM 508MiB(infra/gpu-server/README.md 9-4, PR #162). VRAM · 처리량 모두 여유가 있어 공유 · 직렬화로 얻을 것이 없다
  - 모델 객체 하나를 두 스레드가 같이 쓰지 않는다(ultralytics 추론 객체는 스레드 안전하지 않음). 공유가 필요해지면 추론 구간에 잠금을 걸어 직렬화한다
  - 다시 볼 조건: 카메라를 4대로 늘리거나, `fps_infer`가 15 아래로 떨어질 때(장시간 값은 WBS 5.3 반복 확인 12/17~18에서 확인)
- events: start에만 `frame_objects`(그 프레임 objects 전체)와 `snapshot`. `snapshot`은 start 프레임을 `SNAPSHOT_DIR/{camera_id}/{event_id}.jpg`로 저장한 뒤 `{ts, path}`(규격서 3.2). `SNAPSHOT_DIR`이 없거나 저장에 실패하면 null이고 이벤트는 그대로 발행
- status는 5초마다 발행한다. `state`, `config_source`, `config_version`, `last_error` 중 하나라도 직전 발행값과 다르면 다음 1초 tick에 발행한다. `online`은 이번 RTSP 연결에서 첫 프레임을 받은 상태이며 그 전과 재연결 대기 중에는 `reconnecting`이다.
- 최근 5초의 `fps_in`(수신) · `fps_infer`(처리) · `delay_ms_avg`(ntp 프레임의 recv_ts − ts) · `infer_ms_avg`를 집계한다. 활성 이벤트 수(`active_events`)와 설정 출처·버전·오류는 같은 시점에 읽는다.
- 정상 종료: 작업 스레드 정지 → `RuleEngine.close_all(마지막 처리 프레임 ts, "engine_stop")` 결과 발행 → `pub.close()`(offline이 마지막). 카메라끼리는 동시에 닫음
- CPU 추론: fps가 낮아도 동작하지만, 처리 간격이 `track_lost_ms`(1.5초)를 넘으면 진행 중 이벤트가 track_lost로 끊기고 시작 전 후보도 버려진다. 처리 fps가 2 이상인지 status의 `fps_infer`로 확인한다. 모자라면 cam2를 끄고(`RTSP_URL_CAM2` 비움) cam1만 돌린다

직접 연결할 때는 [엔진 진입점](app/engine_main.py)처럼 접속 전에 카메라별 콜백을 지정한다.
`publish_demo.py`처럼 인자 없이 `pub.start()`를 호출하면 발행만 한다.
```python
for pipe in pipelines.values():
    pipe.publisher.start(on_roi_config=pipe.submit_roi_config)
    pipe.start()
```

수신 중에는 프레임마다 해당 카메라의 `pipe.submit(frame)`을 호출하고 1초마다 `pipe.tick(state, receiver_error)`을 호출한다.
종료 시 `pipe.stop()`은 처리 중인 작업만 마치고 대기 중인 프레임과 설정은 버린다. 이후 `pipe.close()`로 이벤트와 연결을 정리한다.

### 끊김 순간의 발행 (paho 동작)

paho는 QoS 1 메시지를 먼저 내부 큐에 넣고, 소켓이 없으면 `MQTT_ERR_NO_CONN`을 돌려준 뒤 재접속 때(우리 `on_connect` 다음) 스스로 다시 보낸다(paho-mqtt 1.6.1 · 2.1 `Client.publish`). 그래서 발행기는 NO_CONN을 보낸 것으로 보고 자기 큐에서 뺀다(같은 events가 두 번 나가지 않게). paho가 받지 않은 경우(`MQTT_ERR_QUEUE_SIZE`)만 자기 큐에 남긴다. 끊긴 걸 아직 모르는 짧은 순간에 paho로 넘어간 events는 재접속 때 발행기 큐의 events보다 늦게 나갈 수 있다. backend는 seq로 거르므로 update · end는 영향이 없고, start가 늦으면 snapshot · frame_objects만 빠질 수 있다(규격서 4.3에서 허용한 경우와 같음).

### ROI 설정 적용과 복귀

카메라별 우선순위는 **유효한 MQTT 설정 → 시작할 때 읽은 파일 → 설정 없음**이다.
버전은 같은 MQTT 출처 안에서만 비교한다. 파일과 MQTT의 영역을 합치지 않는다.

| 입력 또는 상황 | 엔진 동작 |
|---|---|
| 시작 시 파일이 유효함 | `file`과 파일 버전으로 판정. 원본은 메모리에 보존 |
| 경로 미지정 또는 파일 오류 | `none`, 버전 `null`. 판정 없이 `roi_ids: []`인 detections와 status 발행. 파일 오류는 `last_error`에 기록 |
| `file` 또는 `none`에서 첫 유효 MQTT 수신 | 파일 버전과 무관하게 `mqtt`로 전환 |
| `mqtt`에서 유효한 설정 수신 | 현재보다 높은 버전만 적용. 같은 버전과 이전 버전은 이벤트·타이머를 유지하고 무시 |
| 유효한 설정에 `rois: []` 포함 | `mqtt`와 새 버전을 유지하고 판정 중지. 웹 저장 API는 `roi-full`이 필수 |
| **0바이트 payload** 수신 | `mqtt`에서 시작 시 보존한 파일로 복귀. 유효한 파일이 없으면 `none`. 이미 `file`·`none`이면 판정 유지 |
| MQTT 연결 단절 | 적용 중인 설정으로 계속 판정. 재접속 시 다시 구독하고 브로커에 남아 있는 설정 수신 |

`RuleEngine.update_config()`는 새 규칙을 먼저 준비한다. 교체 시 진행 중 이벤트를 기존 출처·버전과 같은
`event_id`로 한 번씩 종료한다. `end_reason`은 `config_changed`, `ended_at`과 `ts`는 마지막 판정 프레임 시각이다.
후보 시간과 쿨다운은 초기화하고 탐지 모델과 추적기는 유지한다. 새 규칙 생성에 실패하면 기존 판정을 이어간다.

**규칙 호환성** — 일반 ROI에서는 침입, 배회 또는 두 규칙을 함께 사용할 수 있다. `roi-full`은 쓰러짐 전용이다.
현재 이탈(`leaving`)은 판정하지 않는다. 이탈 판정 구현 후에는 이탈을 포함한 설정이 저장 직후와 엔진 재시작 후 모두 적용되는지 다시 검증한다.

- MQTT에서는 같은 ROI에 침입이 없으면 이탈의 선행 조건 위반으로, 침입이 있어도 이탈 미지원으로 **설정 전체를 거부**한다.
- 파일에서는 이탈 단독 규칙이 있는 설정을 거부한다. 기존 `roi_cam1.json`과 `roi_cam1_demo.json`처럼 지원 규칙과 이탈이 섞여 있으면 경고 후 이탈만 제외한다. 이 파일을 그대로 MQTT로 보내면 거부된다.

**오류 확인** — 잘못된 JSON, 다른 카메라 ID, 미지원 규칙은 기존 설정을 유지하고 `last_error`에 원인을 남긴다.
RTSP 수신 오류, 프레임 처리 오류, ROI 설정 오류 순으로 한 건만 표시한다. 정상 설정을 적용하거나 잘못된 MQTT
설정을 삭제하면 해당 오류가 해제된다. 중복·구버전은 오류를 지우지 않는다. 초기 파일이 잘못됐다면 MQTT 삭제 후
파일 오류가 다시 표시된다. 구독 거부 시에는 `[warn] ROI 구독 거부` 로그와 해당 카메라의 토픽 읽기 권한을 확인한다.

### 시연 ROI 전환 절차

**첫 웹 저장은 전체 교체다.** 웹은 로컬 파일을 자동으로 가져오지 않는다. 최초 시드의 `roi-full`만 저장하면
cam1의 대문 앞 배회와 문턱 침입이 빠진다. 시연 환경에 적용하기 전에 아래 순서로 대조한다.

1. **초기 파일 확인** — 실제 컨테이너의 `ROI_CONFIG_PATH`와 `ROI_CONFIG_PATH_CAM2`를 확인한다. 아래는 [시연 Compose](../compose.demo.yaml)의 기본값이다. 환경변수로 경로를 바꿨다면 해당 파일을 기준으로 한다.
2. **DB와 브로커 확인** — R-01 `GET /api/v1/cameras/{camera_id}/rois`로 저장된 버전·시각·전체 영역을 조회한다. 새 구독자로 `cctv/{camera_id}/config/roi`의 retained 설정과 `cctv/{camera_id}/status`를 확인한다. 저장값과 retained의 버전·시각·영역이 다르면 발행 로그부터 확인한다. 최초 저장 전에는 DB 버전이 `null`이고 백엔드는 시드를 발행하지 않는다.
3. **전체 요청 준비** — 파일과 저장값에서 ROI ID, 좌표, 활성 여부, 규칙, 시간대와 판정 시간을 대조한다. 기존 저장값이 있으면 보존할 변경 사항을 반영하고 R-01의 최신 버전을 사용한다.

| 카메라 | 시연 파일 | 최초 저장 시 전환 | 보존할 판정 |
|---|---|---|---|
| cam1 | [roi_cam1_trespass03.json](../docs/interface/samples/roi_cam1_trespass03.json) | file v4 → mqtt v1 | `roi-front` 배회 30초, `roi-door` 침입 500ms, `roi-full` 쓰러짐 2초 |
| cam2 | [roi_cam2_fall_night.json](../docs/interface/samples/roi_cam2_fall_night.json) | file v1 → mqtt v1 | `roi-full` 쓰러짐 2초 |

저장소 루트에서 cam1의 **최초 저장 요청만 미리 출력**하는 예시다. cam2는 위 표의 파일명으로 바꾼다.
파일의 `schema_version`, `camera_id`, `updated_at`, `common.min_conf`는 요청에서 제외한다.
백엔드가 발행 시 `min_conf`를 채운다.

```python
import json
from pathlib import Path

path = Path("docs/interface/samples/roi_cam1_trespass03.json")
config = json.loads(path.read_text(encoding="utf-8"))
body = {
    "config_version": None,  # R-01에서 미저장(null)을 확인한 경우만
    "common": {key: config["common"][key] for key in ("track_lost_ms", "cooldown_ms")},
    "rois": config["rois"],
}
print(json.dumps(body, ensure_ascii=False, indent=2))
```

4. **저장과 적용 확인** — R-02 `PUT /api/v1/cameras/{camera_id}/rois`에 전체 요청을 보낸다. 409면 다시 조회해 변경분을 대조한다. 200은 DB 저장 성공이며 응답의 `applied`에는 이전 설정이 남아 있을 수 있다. 최신 online status에서 `last_error`가 없는지 확인한다. 백엔드가 해당 status를 저장한 뒤 R-01을 다시 조회해 `applied.config_source`가 `mqtt`이고 `applied.config_version`이 저장 버전과 일치하는지 확인한다. cam2는 버전만 보면 전환 여부를 구별할 수 없다.
5. **판정과 재시작 확인** — 새 판정 주기에서 표의 규칙을 확인한다. 대문 앞에만 서 있으면 침입이 발생하지 않고 골목 행인은 두 구역 밖이어야 한다. 엔진 재시작 후에는 초기 파일을 읽고 구독한 뒤 최신 retained 버전을 다시 적용하는지 확인한다.
6. **파일 복귀 확인** — 격리 테스트에서는 연결된 엔진에 해당 테스트 설정 토픽으로 QoS 1·retain의 빈 payload를 보낸다. 실시간 전달 시 retain 플래그가 꺼져 있어도 삭제로 처리한다. status의 출처·버전과 원래 판정이 돌아왔는지 확인한다. 엔진이 끊긴 동안 삭제하면 재구독 시 삭제 알림이 오지 않으므로 기존 MQTT 설정이 남을 수 있다.

**retained 삭제만으로 영구 복귀할 수 없다.** [백엔드 발행기](../backend/app/mqtt/publisher.py)는 최초 접속·재접속 때 DB에 저장된 설정을 다시 발행한다. 시연 판정을 계속 유지하려면 보존한 영역과 규칙을 R-02로 저장해 DB와 브로커 설정을 맞춘다.

### ROI 통합 테스트

기존 Docker PostgreSQL과 Mosquitto가 실행 중인 로컬 환경에서 [통합 테스트](tests/test_roi_mqtt.py)를 실행한다.
저장소 루트에서 Python 3.11 이상과 [백엔드 의존성](../backend/requirements.txt)이 설치된 가상환경을 사용한다.
`DATABASE_URL`은 현재 셸에 설정해 둔다. 드라이버는 `postgresql+asyncpg`, 호스트는 `127.0.0.1` 또는
`localhost`, 포트는 5432, DB는 마이그레이션된 `app`이다. 브로커는 로컬 1883을 사용한다.
두 환경변수 중 하나라도 없으면 테스트가 생략된다.

```powershell
if (-not $env:DATABASE_URL) { throw "로컬 app DB의 DATABASE_URL을 먼저 설정하세요." }
$previousHost = $env:TEST_MQTT_HOST
try {
    $env:TEST_MQTT_HOST = "127.0.0.1"
    .\backend\.venv\Scripts\python.exe -m pytest engine/tests/test_roi_mqtt.py -q -rs -s
} finally {
    $env:TEST_MQTT_HOST = $previousHost
}
```

- 임시 카메라 두 대와 전용 Client ID를 사용한다. 테스트 발행기는 전체 카메라 복구 조회를 생략하고 임시 ID의 설정 토픽만 허용한다. 이벤트는 메모리에서 비교하고 detections·status·LWT는 `test/{camera_id}/...`로 격리한다. 종료 시 임시 DB 행과 테스트용 retained 설정·상태만 정리한다.
- ASGI 클라이언트의 R-01·R-02, 실제 DB 커밋, MQTT 발행·수신과 규칙 판정을 검증한다. 영상·모델은 합성 탐지 입력으로 대체한다. cam1의 문턱 영역을 옮긴 v2에서 침입만 사라지고, 재접속·엔진 재시작 후 v2 복원과 빈 메시지 수신 후 파일 v4 복귀를 확인한다. 실제 카메라 토픽을 비우거나 공유 브로커를 중단할 필요가 없다.

### 단위 테스트와 발행 전용 데모

단위 테스트는 `TEST_MQTT_HOST`를 설정하지 않은 상태에서 `engine/`에서 실행한다. 위 통합 테스트는 별도로 실행한다.
```bash
python -m pytest tests -q
```
Windows에서는 `pip install pytest numpy tzdata`가 먼저 필요하다(판정 규칙의 `Asia/Seoul` 시간대).

아래 발행 전용 데모는 기본적으로 `engine-cam1`을 사용한다. 같은 ID의 엔진 연결을 끊거나 status를 덮어쓸 수 있으므로 별도 실습 환경에서만 실행한다. Git Bash에서 호스트 Python에 `pip install "paho-mqtt==1.6.1"`로 준비한다.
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
export MODEL_PATH="/c/path/to/yolo26s-person-v4.pt"              # 가중치 경로 (커밋 금지)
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
- GPU 추론: 루트 `compose.gpu.yaml`을 덧붙인다(`docker compose -f compose.yaml -f compose.gpu.yaml up -d gst-engine`). pip로 설치되는 torch에 CUDA가 들어 있어 베이스 이미지는 바꾸지 않는다. GPU가 2장이면 `.env`의 `ENGINE_GPU_ID`로 엔진 GPU를 고른다
- 12/13 데스크톱(RTX 4060 Ti, torch 2.15+cu132)에서 시연 영상 15fps를 모든 프레임 추론

## 이미지

- 이름: `{DOCKERHUB_USER}/rookies6-engine:{APP_VERSION}` (규칙은 루트 `CONVENTION.md`)
- 개발 중 공유는 `develop` 태그, 릴리스 이미지는 릴리스 담당자가 올림
