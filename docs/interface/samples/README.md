# MQTT 샘플 메시지 (samples)

MQTT 메시지 규격서 v0.9 3장 예시와 같은 내용입니다. 엔진이 없어도 backend · web · vlm · 판정 규칙 코드를 이 파일로 개발·테스트합니다.

- 규격이 바뀌면 규격서와 이 폴더를 **같은 `[docs(interface)]` 커밋**에서 함께 고칩니다.
- 예시 시각 `1795445017123` = 2026-11-23(월) 23:43:37.123 KST (야간 침입 시간대 안). 다른 명세 예시도 같은 `event_id` · 시각을 이어서 씁니다.
- `min_conf`는 판정 정의서 12장 D-6 확정(12/07)에 따라 엔진 운영 임계값 0.10과 같게 둡니다(12/09 v3 채택 때 정한 값을 12/14 v4 변경 뒤에도 유지, 시연 영상 시험을 0.10으로 함). 예시 `model` 값은 `yolo26s-person-fall-v7`입니다(1/2 변경).

## 파일

| 파일 | 토픽 | 발행 옵션 | 비고 |
|---|---|---|---|
| `detections.json` | `cctv/cam1/detections` | QoS 0 | 규격서 3.1 |
| `event_start.json` | `cctv/cam1/events` | QoS 1 | 규격서 3.2 (침입 start) |
| `event_update.json` | `cctv/cam1/events` | QoS 1 | 추가 예시. 진행 중 5초마다 |
| `event_end.json` | `cctv/cam1/events` | QoS 1 | 규격서 3.2 (침입 end, seq 4) |
| `event_loitering_start.json` | `cctv/cam1/events` | QoS 1 | 추가 예시. 배회 start |
| `event_fall_start.json` | `cctv/cam1/events` | QoS 1 | 추가 예시. 쓰러짐 start (fall 클래스 판정, `hold_ms` · `clear_ms`는 **임시값**, 판정 정의서 6.4 실험 후 확정) |
| `status_online.json` | `cctv/cam1/status` | QoS 1, retain | 규격서 3.3 |
| `status_offline.json` | `cctv/cam1/status` | QoS 1, retain | LWT 내용 (schema_version · camera_id · state 외 모두 null) |
| `roi_cam1.json` | `cctv/cam1/config/roi` | QoS 1, retain | 규격서 3.4 (= 엔진 로컬 파일 초기값). 화면 전체 ROI(roi-full)에 쓰러짐 규칙 포함 |
| `roi_cam1_demo.json` | - (로컬 파일) | - | 낮 시험용. `roi_cam1.json`과 같고 roi-store 침입만 `schedule` null. 엔진 테스트(test_pipeline.py)가 씀. 엔진은 `ROI_CONFIG_PATH`로 지정 |
| `roi_cam1_trespass03.json` | - (로컬 파일) | - | **시연용**. cam1 시연 영상(AI Hub 이상행동 CCTV trespass03, `compose.demo.yaml`) 장면에 맞춘 ROI. 대문 앞(roi-front)에 배회(30초), 대문 문턱(roi-door, 문짝 앞 좁은 칸)에 침입(시간대 제한 없음, min_ms 500), 화면 전체(roi-full)에 쓰러짐. 대문 앞에서 서성이거나 대문을 만지는 것은 침입이 아니고, 대문을 열고 들어갈 때만 침입이 되도록 12/14 나눔(config_version 4, 이전 3은 대문 앞 전체가 침입·배회). 엔진은 `ROI_CONFIG_PATH=/config/roi/roi_cam1_trespass03.json`(compose.demo.yaml 기본값) |
| `roi_cam2_fall_night.json` | - (로컬 파일) | - | **시연용**. cam2 시연 영상(AI Hub 야간 사건사고 IR 쓰러짐, `compose.demo.yaml`)용. 화면 전체(roi-full)에 쓰러짐만(임시 기준 1.2 · 2000 · 3000). 엔진은 `ROI_CONFIG_PATH_CAM2=/config/roi/roi_cam2_fall_night.json`(compose.demo.yaml 기본값) |
| `roi_cam2.json` | `cctv/cam2/config/roi` | QoS 1, retain | 테스트 카메라 ROI 정한 뒤 추가 |

## 침입 이벤트 두 번 재현하기

WBS 3.14 구독·저장 시험용 샘플 발행은 강찬식이 담당한다. 저장소 루트에서 PowerShell 터미널 두 개를 연다. 엔진과 카메라 없이 실행할 수 있다.

**터미널 1**에서 브로커를 시작하고 구독자를 먼저 연결한다. 아래 구독자는 이벤트 6건을 받으면 종료한다.

```powershell
docker compose up -d mosquitto
docker compose exec -T mosquitto mosquitto_sub -h localhost -q 1 -t cctv/cam1/events -C 6 -F '%j'
```

**터미널 2**에서 발행 계획을 확인한 뒤 동일한 샘플을 두 번 발행한다.

```powershell
$publisher = '.\docs\interface\samples\publish_samples.ps1'
powershell -ExecutionPolicy Bypass -File $publisher -Scenario intrusion -DryRun
powershell -ExecutionPolicy Bypass -File $publisher -Scenario intrusion
powershell -ExecutionPolicy Bypass -File $publisher -Scenario intrusion
```

구독 출력에서 같은 event_id에 대해 `start(0) → update(1) → end(4)`가 두 번 나오는지 확인한다. 괄호는 payload의 seq이며 이벤트 토픽의 QoS는 1이다. DB 중복 제거는 백엔드에서 같은 (event_id, seq)가 한 번만 저장되는지 별도로 확인한다.

## 시나리오와 옵션

| 시나리오 | 발행 순서 (JSON 파일명에서 확장자 생략) |
|---|---|
| basic | status_online → roi_cam1 → detections |
| intrusion | event_start → event_update → event_end |
| loitering | event_loitering_start |
| fall | event_fall_start |
| status | status_online |
| offline | status_offline |
| all (기본값) | basic → intrusion → loitering → fall → offline |

`offline`은 LWT 형식의 샘플을 직접 발행한다. `all` 또는 `offline` 뒤에는 브로커에 offline 상태가 남는다. 터미널 2에서 아래 명령으로 online 상태를 복구한다. 기존 ROI 설정은 유지된다.

```powershell
powershell -ExecutionPolicy Bypass -File $publisher -Scenario status
```

| 옵션 | 동작 |
|---|---|
| -BrokerHost / -Port | 기본값은 localhost / 1883이며, localhost는 브로커 컨테이너를 가리킨다. |
| -ServiceName | Docker Compose 브로커 서비스 이름. 기본 mosquitto. |
| -DelayMs | 메시지 간 대기 시간. 기본 500ms. |
| -DryRun | 브로커 접속 없이 JSON을 검증하고 파일·토픽·QoS·retain을 순서대로 표시한다. |
| -IncludeOffline | 기존 호출 호환용. basic 끝에 offline을 추가한다. all은 기본으로 offline을 한 번 발행한다. |
