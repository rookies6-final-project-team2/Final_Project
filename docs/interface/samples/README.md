# MQTT 샘플 메시지 (samples)

MQTT 메시지 규격서 v0.9 3장 예시와 같은 내용입니다. 엔진이 없어도 backend · web · vlm · 판정 규칙 코드를 이 파일로 개발·테스트합니다.

- 규격이 바뀌면 규격서와 이 폴더를 **같은 `[docs(interface)]` 커밋**에서 함께 고칩니다.
- 예시 시각 `1795445017123` = 2026-11-23(월) 23:43:37.123 KST (야간 침입 시간대 안). 다른 명세 예시도 같은 `event_id` · 시각을 이어서 씁니다.
- `min_conf`는 판정 정의서 12장 D-6 확정(12/07)에 따라 모델 운영 임계값(v3 0.10, 12/09 채택)과 같게 둡니다. 예시 `model` 값도 `yolo26s-person-v3`입니다.

## 파일

| 파일 | 토픽 | 발행 옵션 | 비고 |
|---|---|---|---|
| `detections.json` | `cctv/cam1/detections` | QoS 0 | 규격서 3.1 |
| `event_start.json` | `cctv/cam1/events` | QoS 1 | 규격서 3.2 (침입 start) |
| `event_update.json` | `cctv/cam1/events` | QoS 1 | 추가 예시. 진행 중 5초마다 |
| `event_end.json` | `cctv/cam1/events` | QoS 1 | 규격서 3.2 (침입 end, seq 3) |
| `event_loitering_start.json` | `cctv/cam1/events` | QoS 1 | 추가 예시. 배회 start |
| `event_fall_start.json` | `cctv/cam1/events` | QoS 1 | 추가 예시. 쓰러짐 start (`aspect_ratio_min` · `hold_ms` · `clear_ms`는 **임시값**, 판정 정의서 6.4 실험 후 확정) |
| `status_online.json` | `cctv/cam1/status` | QoS 1, retain | 규격서 3.3 |
| `status_offline.json` | `cctv/cam1/status` | QoS 1, retain | LWT 내용 (schema_version · camera_id · state 외 모두 null) |
| `roi_cam1.json` | `cctv/cam1/config/roi` | QoS 1, retain | 규격서 3.4 (= 엔진 로컬 파일 초기값). 화면 전체 ROI(roi-full)에 쓰러짐 규칙 포함 |
| `roi_cam1_demo.json` | - (로컬 파일) | - | 낮 시연용. `roi_cam1.json`과 같고 roi-store 침입만 `schedule` null. 엔진은 `ROI_CONFIG_PATH`로 지정 |
| `roi_cam2.json` | `cctv/cam2/config/roi` | QoS 1, retain | 테스트 카메라 ROI 정한 뒤 추가 |

## mock 발행 (Mosquitto 실행 중일 때)

```powershell
# 브로커 컨테이너 안의 mosquitto_pub 사용 (저장소 루트에서)
docker compose exec -T mosquitto mosquitto_pub -h localhost -t cctv/cam1/status -q 1 -r -s < docs/interface/samples/status_online.json
docker compose exec -T mosquitto mosquitto_pub -h localhost -t cctv/cam1/config/roi -q 1 -r -s < docs/interface/samples/roi_cam1.json
docker compose exec -T mosquitto mosquitto_pub -h localhost -t cctv/cam1/events -q 1 -s < docs/interface/samples/event_start.json
docker compose exec -T mosquitto mosquitto_pub -h localhost -t cctv/cam1/detections -q 0 -s < docs/interface/samples/detections.json
docker compose exec -T mosquitto mosquitto_pub -h localhost -t cctv/cam1/events -q 1 -s < docs/interface/samples/event_end.json

# 구독 확인
docker compose exec mosquitto mosquitto_sub -h localhost -t "cctv/#" -v
```

- `mosquitto` 서비스는 3.5 브로커 설정(서다영)에서 `compose.yaml`에 추가됩니다. 그 전에는 로컬에 설치한 `mosquitto_pub`으로 `-h localhost -f <파일>`을 써도 됩니다.

## 순차 발행 스크립트 (`publish_samples.ps1`)

샘플 JSON을 시나리오 순서대로 이어서 발행할 때는 [publish_samples.ps1](publish_samples.ps1)을 사용합니다.
(Windows 기본 실행 정책에서 차단되면 `powershell -ExecutionPolicy Bypass -File ...`로 실행하거나 `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`를 1회 설정하세요.)

```powershell
# 전체 시나리오 순차 발행 (status_online → roi_cam1 → 침입 start/detections/update/end → 배회 start → 쓰러짐 start)
powershell -ExecutionPolicy Bypass -File .\docs\interface\samples\publish_samples.ps1

# 시나리오 선택 (all | basic | intrusion | loitering | fall | status | offline)
powershell -ExecutionPolicy Bypass -File .\docs\interface\samples\publish_samples.ps1 -Scenario basic
powershell -ExecutionPolicy Bypass -File .\docs\interface\samples\publish_samples.ps1 -Scenario intrusion -DelayMs 1000

# 로컬에 설치한 mosquitto_pub 사용
powershell -ExecutionPolicy Bypass -File .\docs\interface\samples\publish_samples.ps1 -Mode local -BrokerHost localhost -Port 1883

# 브로커 없이 명령·JSON 유효성만 확인
powershell -ExecutionPolicy Bypass -File .\docs\interface\samples\publish_samples.ps1 -DryRun
```

| 옵션 | 기본값 | 설명 |
|---|---|---|
| `-Scenario` | `all` | `all`(전체), `basic`(상단 5개 예시), `intrusion`, `loitering`, `fall`, `status`, `offline` |
| `-Mode` | `docker` | `docker`(`docker compose exec -T mosquitto mosquitto_pub`) 또는 `local`(로컬 `mosquitto_pub`) |
| `-BrokerHost` / `-Port` | `localhost` / `1883` | 브로커 접속 호스트 및 포트 |
| `-DelayMs` | `500` | 메시지 간 대기 시간(ms) |
| `-IncludeOffline` | 꺼짐 | `all`/`basic` 완료 후 `status_offline.json` 추가 발행 |
| `-DryRun` | 꺼짐 | 실제 발행 없이 JSON 파싱과 실행 명령만 확인 |
