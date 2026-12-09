# engine

AI 엔진: GStreamer RTSP 수신, 프레임별 타임스탬프 추출 → (예정) 사람 탐지·추적, ROI 판정, MQTT 발행

## 현재 상태 (`develop`)

- RTSP 수신 + 프레임별 PTS / NTP 절대시각 추출 + 자동 재연결까지 구현
- 탐지 어댑터는 `main(on_frame=소비자)` 또는 `CameraReceiver(cam_id, url, on_frame=소비자)`로 연결한다. 소비자는 디코딩한 프레임마다 `ReceivedFrame` 하나를 받는다.
- `bgr`는 보관 가능한 원본 크기 `uint8[height,width,3]` 복사본이다. `camera_id`, `width`, `height`, `recv_ts`와 함께 전달한다. 시각은 UTC Unix 밀리초이며, RTCP SR 기준 시각이 있으면 `ts_source="ntp"`, 없으면 `ts_source="recv"`와 `ts=recv_ts`를 사용한다.
- 소비자는 카메라별 스트리밍 스레드에서 동기 호출된다. 시간이 오래 걸리는 추론은 소비자에서 작업 큐로 넘긴다. `PRINT_EVERY`는 로그 주기에만 적용된다.
- 프레임 키는 `(camera_id, engine_run_id, frame_seq)`다. 실행 ID(UUID)는 한 엔진 프로세스의 모든 카메라가 공유한다. 번호는 카메라별로 0부터 시작하고 RTSP 재연결 후에도 이어진다. 엔진 프로세스를 재시작하면 실행 ID가 바뀌고 번호도 0부터 다시 시작한다.

## 구조

```
engine/
├─ Dockerfile           # Ubuntu 24.04 + GStreamer 1.24 + Python(gi) + numpy
├─ .dockerignore
└─ app/
   └─ rtsp_receiver.py  # 수신 파이프라인, 타임스탬프 추출, 재연결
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
| `RTSP_URL` | `rtsp://mediamtx:8554/cam1` | 실물 cam1 중계 주소. 원본은 `.env`의 `CAM1_RTSP_SOURCE`에서 설정 |
| `RTSP_URL_CAM2` | `rtsp://mediamtx:8554/cam2` | 중간발표에서 이벤트를 처리할 가상 카메라 |
| `RTSP_URL_CAM3`, `RTSP_URL_CAM4` | 빈 값 | 중간발표에서는 프론트 표시 전용. 추후 해당 값을 `rtsp://mediamtx:8554/cam3`, `rtsp://mediamtx:8554/cam4`로 지정하면 엔진 수신 활성화 |
| `RTSP_LATENCY_MS` | `200` | 지터버퍼 최대 대기(ms) |
| `PRINT_EVERY` | `30` | N 프레임마다 로그 1줄 |

## 의존성 설치

- 모든 의존성은 `Dockerfile`에서 apt로 설치 (GStreamer 플러그인, `python3-gi`, `python3-numpy`)
- GStreamer Python 바인딩(`gi`)은 pip 설치가 까다로워 **컨테이너 안에서 개발·실행하는 것을 기본**으로 함
- YOLO 등 pip 패키지를 추가하게 되면 이 폴더에 `requirements.txt`를 만들고 `Dockerfile`에서 설치
- GPU 추론을 붙일 때는 베이스 이미지를 `nvidia/cuda:*-runtime-ubuntu24.04` 계열로 바꾸고 compose에 GPU 설정 추가 (infra와 함께 진행)

## 이미지

- 이름: `{DOCKERHUB_USER}/rookies6-engine:{APP_VERSION}` (규칙은 루트 `CONVENTION.md`)
- 개발 중 공유는 `develop` 태그, 릴리스 이미지는 릴리스 담당자가 올림
