# Docker GStreamer 환경 구축 가이드

가상 카메라 `dockisig/mediamtx-cam1:1.1.0`(MediaMTX)에서 RTSP 영상을 받아
**GStreamer로 프레임별 타임스탬프를 추출하는 컨테이너**를 만들고 Docker Hub에 push하는 과정

```
[mediamtx-cam1 컨테이너]                  [gst-engine 컨테이너]
 cam1.mp4 ──ffmpeg 반복송출──▶ MediaMTX ──RTSP :8554/cam1──▶ rtspsrc → 디코딩 → appsink
                              │                              └ 프레임 + PTS + NTP 절대시각
                              └─WebRTC :8889/cam1──▶ 브라우저(웹 대시보드)
```

---

## 1. 폴더 구조

> 이 문서는 저장소 `infra/` 에 있지만, **모든 명령은 저장소 루트(compose.yaml 있는 곳)에서 실행**합니다.

```
(저장소 루트)/
├─ compose.yaml                 # mediamtx + gst-engine + mosquitto 함께 실행
├─ compose.demo.yaml            # cam1 · cam2(가상 카메라)에 시연용 송출 영상을 넣어 띄울 때 덧붙임 (2-5)
├─ compose.gpu.yaml             # 엔진을 NVIDIA GPU로 추론할 때 덧붙임 (ENGINE_GPU_ID)
├─ .env.example                 # 복사해서 .env 로 사용 (Docker Hub ID, 태그 등)
├─ infra/
│  ├─ README.md                 # 이 문서
│  ├─ app-server/               # AWS app-server 배포 compose (nginx · backend · 송출 mediamtx · mosquitto TLS). app-server/README.md
│  ├─ demo/
│  │  └─ trespass03_blur.json   # 시연 영상 전용 블러 위치 (번호판 · 오검출 자리 좌표, 2-5)
│  ├─ mediamtx/
│  │  └─ mediamtx.yml           # MediaMTX 설정: cam1 · cam2 가상 카메라 · cam3 · cam4 실제 카메라 직접 수신 · 공통 녹화 · Playback (2-2)
│  ├─ mosquitto/
│  │  └─ mosquitto.conf          # MQTT 브로커 설정 (4-5)
│  └─ scripts/
│     ├─ check_playback_lag.py  # 녹화 반영 지연 측정 (4-6)
│     └─ make_demo_video.py     # 시연용 송출 영상 자르기 · 재인코딩 · 블러 · ffprobe 기록 (2-5)
└─ engine/                      # AI 엔진 (현재: GStreamer 수신부, 자세한 내용은 engine/README.md)
   ├─ Dockerfile                # GStreamer 1.24 + Python 이미지
   ├─ .dockerignore
   └─ app/
      └─ rtsp_receiver.py       # 카메라 여러 대(최대 8대) 동시 RTSP 수신 + 타임스탬프 추출 + 카메라별 재연결
```

---

## 2. 가상 카메라(MediaMTX) 먼저 띄워보기

### 2-1. 이미지 받기

```powershell
docker pull dockisig/mediamtx-cam1:1.1.0
```

이 이미지 구성 (Docker Hub 레이어 기준)
- Alpine 3.24 + FFmpeg + MediaMTX 실행파일(`ENTRYPOINT ["/mediamtx"]`)
- `/mediamtx.yml` 설정 파일, `/videos/cam1.mp4` 영상
- `/windows/` 아래에 `compose.yaml`, `run_cam1.cmd`, `run_cam1.py` 원본 포함

### 2-2. 설정 파일 확인 (스트림 경로·포트 확인용)

```powershell
docker run --rm --entrypoint cat dockisig/mediamtx-cam1:1.1.0 /mediamtx.yml
```
`paths:` 아래 이름이 스트림 경로. 이 문서는 `cam1`로 가정함
다른 이름이면 `.env`의 `RTSP_URL` 끝부분만 수정하면 됨

**저장소의 MediaMTX 설정 (`infra/mediamtx/mediamtx.yml`)**

위 원본을 기반으로 만든 파일이고, `compose.yaml`이 컨테이너의 `/mediamtx.yml`로 마운트해 **이미지 기본 설정을 통째로 대체**합니다.

| 항목 | 내용 | 쓰는 곳 |
|---|---|---|
| `pathDefaults` | 모든 경로 공통 녹화 (`/recordings/{경로}`, fmp4, 5일 보관, 팀 GPU 서버와 같음 #198). 영상이 들어오는 경로만 파일이 생김 | 녹화 구간 (cam1~cam4) |
| `cam1` | 가상 카메라 (`cam1.mp4` 반복 송출) | 엔진 cam1 |
| `cam2` | 가상 카메라 (야간 IR 쓰러짐 영상). 평소 대기, `compose.demo.yaml`을 덧붙이면 반복 송출 (2-5) | 엔진 cam2 |
| `cam3` · `cam4` | 교육장 실제 카메라(출입구 · 실내). 수집 MediaMTX가 카메라에서 직접 수신(pull). 원본 주소는 `.env`의 `CAM3_RTSP_SOURCE` · `CAM4_RTSP_SOURCE` → compose가 `MTX_PATHS_CAM3/4_SOURCE`로 넣음 (6장) | 엔진 cam3 · cam4 |
| `playback: yes`, `playbackAddress: :9996` | 녹화 구간 조회 · 재생 API (4-6) | 5.1 시간축 검증, 구간 영상(3.17) |

- 이 파일에 없는 설정은 MediaMTX **기본값**이 됩니다. 예를 들어 `playback`은 기본값이 `no`라서, 이 줄이 빠지면 9996 포트가 열려 있어도 응답하지 않습니다
- 설정을 고친 뒤에는 `docker compose up -d --force-recreate mediamtx`로 다시 띄웁니다

### 2-3. 단독 실행

> `docker compose`로 이미 띄워 둔 상태면 이름·포트가 겹쳐 실패합니다. 먼저 `docker compose down` 하세요.
> 아래 `docker run`은 저장소 설정(`infra/mediamtx/mediamtx.yml`)을 마운트하지 않으므로 이미지 기본 설정(cam1만, Playback 꺼짐)으로 뜹니다. 이미지 자체 확인용입니다.

```powershell
docker run -d --name mediamtx -p 8554:8554 -p 8888:8888 -p 8889:8889 -p 8189:8189/udp -p 9997:9997 -p 9996:9996 dockisig/mediamtx-cam1:1.1.0
```

| 옵션 | 의미 |
|---|---|
| `-d` | 백그라운드 실행 (터미널을 바로 돌려받음) |
| `--name mediamtx` | 컨테이너 이름. 이후 `docker logs mediamtx`, `docker rm -f mediamtx`처럼 이름으로 다룸 |
| `-p 8554:8554` | `PC 포트:컨테이너 포트` 연결. PC의 `localhost:8554`로 들어오면 컨테이너 8554로 전달 |
| `-p 8189:8189/udp` | WebRTC 영상 데이터는 UDP로 오가므로 `/udp`를 반드시 붙임 |

**실행 확인**
```powershell
docker ps                     # STATUS 가 Up ... 이면 실행 중
docker logs -f mediamtx       # Ctrl+C 로 로그 보기 종료 (컨테이너는 계속 실행됨)
```
로그에 아래와 비슷한 줄이 보이면 정상입니다.
- `[RTSP] listener opened on :8554` : RTSP 서버 열림
- `[path cam1] runOnInit command started` : 내장 FFmpeg가 cam1.mp4 반복 송출 시작
- `is publishing to path 'cam1'` : cam1 경로에 영상이 들어오는 중 (이 줄이 있어야 수신 가능)

| 포트 | 용도 |
|---|---|
| 8554 | RTSP – AI 엔진(GStreamer), VLC |
| 8889 (+8189/udp) | WebRTC – 웹 대시보드 |
| 8888 | HLS |
| 9997 | Control API |
| 9996 | Playback API (녹화 구간 재생) |

### 2-4. 확인

- VLC → *미디어 → 네트워크 스트림 열기* → `rtsp://localhost:8554/cam1`
- 브라우저 → `http://localhost:8889/cam1` (WebRTC)
- (API 켜진 경우) 브라우저 → `http://localhost:9997/v3/paths/list` → `cam1`의 `"ready": true` 확인

확인했으면 정리:
```powershell
docker rm -f mediamtx
```

### 2-5. 시연용 송출 영상 만들기 (WBS 3.4)

원본 영상을 영상 스트림 명세서 v0.6 4장 공통 출력 규격으로 바꾸고, cam1 경로로 반복 송출합니다. 아래 명령은 Git Bash 기준이고 저장소 루트에서 실행합니다.

| 항목 | 목표 | 근거 |
|---|---|---|
| 트랙 | 영상 1개, 오디오 없음 | 명세서 4장 |
| 코덱 | H.264 Constrained Baseline, B-frame 없음 (`has_b_frames=0`) | 명세서 4장, RQ-STR-1. B-frame이 있으면 WebRTC 재생이 안 됨 (7. 자주 나는 오류) |
| 키프레임 | 1초 (15fps에서 GOP 15) | 명세서 4장 |
| 해상도 · fps | 1280x720, 15fps (비율 유지, 남는 곳은 검은 여백) | 명세서 4장 상한 1920x1080 · 15fps. ROI · bbox가 송출 화면 기준 0~1 좌표라 cam1 기존 크기를 유지 |
| 비트레이트 | 1.8 Mbps 목표 (720p 상한 2 Mbps) | 명세서 4장 |
| 반복 경계 | 첫 · 마지막 장면에 사람 없음 | 명세서 0장, RQ-STR-1 |
| 얼굴 · 번호판 | 식별 가능한 얼굴 블러. 번호판도 함께 가림 | 명세서 0장 영상 취급 (번호판은 개인정보라 함께 가림, 해석) |
| 보관 | 원본 · 변환 영상은 저장소와 공개 링크에 올리지 않음. 로컬 `videos/demo/` (`.gitignore`) | 명세서 0장 |

**1) 준비**: ffmpeg · ffprobe가 PATH에 있어야 하고, 블러와 경계 확인에는 `pip install ultralytics opencv-python`이 필요합니다. 기본 Python에 깔면 numpy 2.x 때문에 다른 패키지와 충돌할 수 있어 저장소 안 가상환경(`python -m venv .venv`, `.gitignore`에 있음)을 권장합니다. 첫 실행 때 사람 탐지 `yolo11n.pt`와 얼굴 위치용 `yolo11n-pose.pt`를 자동으로 받습니다 (`--model`로 팀 v3 `best.pt`도 지정 가능).

**2) 원본 확인**: 원본 규격을 기록하고, 사람이 없는 구간을 찾습니다.
```bash
mkdir -p videos/demo
python infra/scripts/make_demo_video.py videos/demo/원본.mp4 --probe-only
# 20초 간격 썸네일 16칸 (0초, 20초, 40초 ...). 사람이 없는 칸 근처를 VLC에서 프레임 단위로 확인
ffmpeg -v error -y -i videos/demo/원본.mp4 -vf "fps=1/20,scale=320:-1,tile=4x4" -frames:v 1 videos/demo/overview.png
```
`--probe-only`는 변환 전 규격을 `원본.mp4.ffprobe.json`에 남깁니다(변환 전 증빙). 시작 · 끝 모두 앞뒤 1초 이상 사람이 없는 초를 고릅니다.

**3) 자르기 · 재인코딩 · 블러 · ffprobe 기록**: `--ss` · `--to`는 사람이 없는 장면의 초입니다.
```bash
# 블러 위치 파일이 필요 없는 영상 (얼굴만 블러)
python infra/scripts/make_demo_video.py videos/demo/원본.mp4 videos/demo/결과.mp4 --ss <시작초> --to <끝초> --blur --check-edges

# 블러 위치 파일이 있는 영상 (예: 시연 영상 trespass03)
python infra/scripts/make_demo_video.py videos/demo/146-5_cam02_trespass03_place01_day_summer.mp4 videos/demo/demo_cam1.mp4 \
  --ss 150 --to 301.5 --blur --annot infra/demo/trespass03_blur.json --check-edges
```
- `--blur`: 사람을 찾고(YOLO), 자세 추정(YOLO pose)의 눈 · 코 · 귀 위치로 얼굴만 흐리게 합니다. 점을 못 찾은 프레임은 직전 얼굴 위치, 어깨 위, 사람 박스 위쪽 순으로 어림합니다.
- `--annot`: 영상별 블러 위치 파일입니다. 번호판은 자동으로 찾지 못하므로 보이는 번호판의 시각별 좌표(`plates`)와, 사람으로 잘못 잡히는 고정 물체 자리(`ignore_person`)를 적습니다. 번호판이 안 보이거나 원본에 이미 가려져 있고 오검출도 없으면 뺍니다. 형식은 `infra/demo/trespass03_blur.json`과 스크립트의 `load_annot` 설명을 봅니다.

끝에 `[OK]`만 나오면 규격을 만족합니다. `videos/demo/demo_cam1.mp4.ffprobe.json`이 ffprobe 기록이고, 결과 표를 아래 "송출 파일 기록"에 옮겨 적습니다. `[NG] 반복 경계`가 나오면 `--ss` · `--to`를 옮깁니다.

**4) cam1으로 송출**: `compose.demo.yaml`이 이미지 안 `/videos/cam1.mp4`를 시연 영상으로 가립니다. 파일이 없으면 Docker가 같은 이름의 빈 폴더를 만들어 송출이 실패하므로 3)을 먼저 합니다.
```bash
docker compose -f compose.yaml -f compose.demo.yaml up -d --force-recreate mediamtx
ffprobe -v error -rtsp_transport tcp -show_entries stream=codec_name,profile,width,height,r_frame_rate,has_b_frames -of default=nw=1 rtsp://localhost:8554/cam1
```
반복 경계를 두 번 넘기며 끊김이 없는지는 320초를 받아 프레임 간격을 봅니다 (151.5초 파일 기준, 약 5분).
```bash
ffprobe -v error -rtsp_transport tcp -read_intervals "%+320" -select_streams v -show_entries frame=best_effort_timestamp_time -of csv=p=0 rtsp://localhost:8554/cam1 \
  | python -c "import sys; t=[float(x.strip(',')) for x in sys.stdin.read().split() if x.strip(',') not in ('N/A','')]; d=[b-a for a,b in zip(t,t[1:])]; print('프레임',len(t),'최대 간격',round(max(d),3),'끊김(>0.1초)',sum(x>0.1 for x in d),'역전',sum(x<=0 for x in d))"
```
원래 영상으로 되돌릴 때는 `docker compose up -d --force-recreate mediamtx`입니다.

**5) cam2 야간 IR 쓰러짐 (12/14)**: `compose.demo.yaml`은 평소 대기 상태인 cam2(가상 카메라)에도 `videos/demo/demo_fall_night.mp4`를 반복 송출합니다(경로 이름 `DEMO_CAM2_VIDEO`). 엔진은 cam2를 `rtsp://mediamtx:8554/cam2`로 받고 ROI `roi_cam2_fall_night.json`(화면 전체 · 쓰러짐)을 씁니다. 두 파일이 모두 있어야 송출됩니다.
```bash
docker compose -f compose.yaml -f compose.demo.yaml up -d --force-recreate mediamtx gst-engine
ffprobe -v error -rtsp_transport tcp -show_entries stream=codec_name,profile,width,height,r_frame_rate,has_b_frames -of default=nw=1 rtsp://localhost:8554/cam2
```

**송출 파일 기록**

| 파일 | 원본 · 구간 | 길이 | 코덱 · 프로파일 | B-frame | 해상도 · fps | 키프레임 | 비트레이트 | 경계 사람 수 | 블러 | 날짜 |
|---|---|---|---|---|---|---|---|---|---|---|
| `demo_cam1.mp4` (시연용 침입 · 배회) | AI Hub 이상행동 CCTV `146-5_cam02_trespass03_place01_day_summer.mp4` (3840x2160, 29.97fps, High, B-frame 있음) 150~301.5초 | 151.533s · 2273프레임 | H.264 Constrained Baseline | 0 | 1280x720 · 15 | 1.0초 | 1806 kbps | 첫 0 · 끝 0 (짐 더미 오검출은 `ignore_person`으로 제외) | 얼굴(자세 추정 눈 · 코 · 귀) · 번호판(`infra/demo/trespass03_blur.json`) | 12/12 |
| `demo_fall_night.mp4` (시연용 쓰러짐, cam2) | 앞 45초: 같은 클립 프레임으로 만든 사람 없는 합성 배경(정지 화면). 뒤 15.067초: AI Hub 야간 사건 사고 대응 IR 데이터셋 사건사고데이터이미지 val `R00006` 카메라2 2021-09-23 03시 클립 004, 프레임 4~229 (1920x1080 JPEG 15fps 연속 프레임). 12/14 첫 판은 클립 15.067초만 반복 | 60.067s · 901프레임(배경 45초 + 클립 15.067초) | H.264 Constrained Baseline | 0 | 1280x720 · 15 | 1.0초 | 1813 kbps | 첫 0 · 끝 1 (배경에는 사람 없음. 45초에 누운 사람이 나타나고, 반복 경계에서 사라짐) | 없음(작은 IR 뒷모습, 번호판은 원본에서 가려짐) | 12/15 |
| (샘플) cam1 기본 영상 변환 | 디폴트 이미지 `/windows/videos/cam1.mp4` 20~50초 | 30.000s · 450프레임 | H.264 Constrained Baseline | 0 | 1280x720 · 15 | 1.0초 | 1837 kbps | 첫 8 · 끝 5 (NG) | 얼굴(자세 추정) | 12/13 |

- trespass03 장면: 0~9초 사람 없음, 12초 등장, 약 62~133초 대문 앞 체류(배회), 133~137초 대문 진입(침입), 141~145초 담 안쪽 마당, 146~151.5초 사람 없음. 담 너머 파란 천 짐 더미(x 0.347~0.384, y 0.199~0.321)는 사람으로 잘못 잡혀 블러 위치 파일 `ignore_person`으로 제외했고, 침입 ROI에서도 빼야 함
- trespass03 번호판: 택배 트럭 35.67~36.0초, 검정 승용차 72.2~79.8초를 블러 위치 파일로 가림. 주차된 흰 차 · 왼쪽 검은 차와 트럭 36.07초 이후는 원본(AI Hub)에 이미 블러가 있음
- trespass03 cam1 송출 확인 (12/13, 로컬 compose + `compose.demo.yaml`): RTSP ffprobe h264 Constrained Baseline · 1280x720 · has_b_frames 0 · 15/1. 320초(반복 경계 2회) 수신 4796프레임, 간격 0.067초 일정, 끊김 0, 시각 역전 0
- demo_fall_night 장면(12/15 60초 판): 0~45초 사람 없음(합성 배경, v4 conf 0.05까지 낮춰도 검출 0), 45초 누운 사람 등장, 약 47초 fall start(조건 만족 2초 뒤), 반복 경계(60초)에서 사람이 사라져 약 1.5초 뒤 track_lost end → 바퀴(60초)당 fall 1건. 12/14 첫 판(15초 반복)은 15초마다 fall 1건이 나와 카드가 계속 쌓여 배경 구간을 붙임
  - 12/17 팀 GPU 서버 11분 측정: 60초마다 fall 1건은 같지만 지속이 약 6.5초(track_lost)로 12/15(약 14.5초)보다 짧음. 시작이 약 8초 늦어진 것으로 보이며 원인(규칙 · ROI · 모델 설정 변경) 확인 중
- 샘플 행은 스크립트 동작 확인용입니다. 기본 영상(79.5초, High, 키프레임 2초)은 모든 구간에 사람이 2명 이상 있어 반복 경계 조건을 맞출 수 없습니다 (12/13 확인)
- 디폴트 영상 꺼내기: `docker create --name tmpcam dockisig/mediamtx-cam1:1.1.0` → `MSYS_NO_PATHCONV=1 docker cp tmpcam:/windows/videos/cam1.mp4 videos/demo/cam1_default.mp4` → `docker rm tmpcam` (`/videos/cam1.mp4`는 이 파일을 가리키는 링크라 Windows에서 바로 복사되지 않음)

---

## 3. GStreamer 이미지 이해하기 (`engine/Dockerfile`)

| 패키지 | 들어있는 것 | 왜 필요한가 |
|---|---|---|
| gstreamer1.0-tools | `gst-launch-1.0`, `gst-inspect-1.0` | 파이프라인 테스트 |
| plugins-base | `videoconvert`, `appsink` | 색공간 변환, 파이썬으로 프레임 꺼내기 |
| plugins-good | `rtspsrc`, `rtph264depay` | **RTSP 수신 핵심** |
| plugins-bad | `h264parse`, `h265parse` | 스트림 파싱 |
| plugins-ugly | `x264enc` 등 | 인코딩(필요 시) |
| libav | `avdec_h264` | H.264 디코딩 |
| python3-gi, python3-gst-1.0, gir1.2-* | `import gi` | 파이썬에서 GStreamer 사용 |
| python3-numpy | | 프레임 → numpy 배열 (YOLO 입력) |

베이스를 **Ubuntu 24.04**로 한 이유: GStreamer **1.24**가 들어 있어서
`rtspsrc add-reference-timestamp-meta`(1.22+)로 **송출측 NTP 절대시각을 프레임마다 받을 수 있음** → 수행계획서의
"프레임별 타임스탬프로 녹화 구간과 검출 결과 매칭", "송출·수신 시각 차이 측정"에 바로 쓰임

### 수신 파이프라인 (`engine/app/rtsp_receiver.py`)

한 Python 프로세스에서 카메라 여러 대(cam1 ~ cam8 중 주소가 있는 카메라)를 동시에 받습니다. 카메라마다 아래 파이프라인과 프레임 카운터 · 재연결 상태를 따로 두고, GLib 메인 루프 하나에서 관리합니다.
```
rtspsrc location=<카메라 주소> latency=200 protocols=tcp   (영상 H.264 트랙만 선택)
  ! rtph264depay ! h264parse ! avdec_h264 ! videoconvert
  ! video/x-raw,format=BGR
  ! appsink emit-signals=true max-buffers=1 drop=true sync=false
```
- `protocols=tcp` : Docker/Windows 환경에서 UDP 패킷 손실·방화벽 문제 회피
- 영상 트랙만 선택 : 실제 카메라가 함께 보내는 오디오 · 메타데이터 트랙은 요청하지 않음
- `max-buffers=1 drop=true sync=false` : 추론이 느려도 **항상 최신 프레임만** 처리 (지연 누적 방지)
- `format=BGR` : OpenCV/YOLO가 바로 쓰는 형식
- **카메라별 재연결** (스트림 장애 복구 요구사항): 에러 · EOS를 받거나, `STALL_SEC`(기본 10초) 동안 프레임이 없으면 **그 카메라만** 정리하고 3초 뒤 다시 접속. 다른 카메라 수신은 계속됨

| 환경변수 | 기본값 | 설명 |
|---|---|---|
| `RTSP_URL` | `rtsp://mediamtx:8554/cam1` | cam1 주소 |
| `RTSP_URL_CAM2` ~ `RTSP_URL_CAM8` | (비어 있음) | cam2 ~ cam8 주소. 값이 있는 카메라만 수신. **모두 비어 있으면 cam1만 수신** |
| `STALL_SEC` | `10` | 이 시간(초) 동안 프레임이 없으면 해당 카메라만 재연결 |
| `RTSP_LATENCY_MS`, `PRINT_EVERY` | `200`, `30` | 지터버퍼 지연, 카메라별 로그 간격(프레임) |

로그 예시 (12/8 당시 cam2에 실습실 테스트 카메라를 연결해 `docker compose up` 실행한 출력. 지금 cam2는 가상 카메라):
```
gst-engine  | [info] GStreamer GStreamer 1.24.2
gst-engine  | [info] 수신 카메라: cam1, cam2
gst-engine  | [cam1] [info] 연결 시도: rtsp://mediamtx:8554/cam1
gst-engine  | [cam2] [info] 연결 시도: rtsp://mediamtx:8554/cam2
gst-engine  | [cam1] [info] 첫 프레임 수신 1280x720 (누적 1)
gst-engine  | [cam2] [frame 240] 1280x720 pts_s=15.952 ntp=2026-12-08T05:20:15.245657+00:00 delay_ms=8.4 mean=114.2
gst-engine  | [cam1] [frame 4350] 1280x720 pts_s=290.063 ntp=2026-12-08T05:20:16.251787+00:00 delay_ms=6.4 mean=81.6
```

**[info] · [warn] 줄**

| 로그 | 의미 |
|---|---|
| `gst-engine  \|` | compose가 붙여주는 접두어. 어느 컨테이너의 로그인지 표시 |
| `[cam1]`, `[cam2]` | 어느 카메라의 로그인지 표시 |
| `GStreamer 1.24.2` | 컨테이너 안 GStreamer 버전. 1.22 이상이어야 `ntp` 값을 받을 수 있음 |
| `수신 카메라: cam1, cam2` | 이번 실행에서 받는 카메라 목록. `RTSP_URL_CAM2`가 비어 있으면 `cam1`만 |
| `연결 시도: rtsp://...` | 접속하는 RTSP 주소 (`.env`의 `RTSP_URL` · `RTSP_URL_CAM2`) |
| `첫 프레임 수신` | 접속 후 첫 프레임. 이때 연속 재연결 횟수가 0으로 돌아감 |
| `수신 중단: 에러` / `EOS 수신` / `프레임 수신 정체 N초` / `첫 프레임 미수신 N초` | 그 카메라만 정리. 바로 다음 줄에 `3초 후 재연결 (연속 N회째)` |

**[frame] 줄의 각 변수** (`[cam1] [frame 4350]` 줄 기준. 아래 표의 예시 값은 11/23 단일 카메라 실행 기준)

| 변수 | 예시 값 | 의미 | 활용 |
|---|---|---|---|
| `frame` | `60` | 엔진 시작 후 그 카메라에서 받은 **프레임 누적 순번** (카메라별로 따로 세고, 재연결해도 이어서 셈). `PRINT_EVERY=30`이라 30프레임마다 1줄만 출력하며, 나머지 프레임도 모두 처리 중 | 수신이 끊기지 않고 진행되는지 확인 |
| 해상도 | `1280x720` | 디코딩된 영상 크기 (가로x세로). 이 크기의 BGR numpy 배열 `frame`이 만들어짐 | YOLO 입력 크기, 바운딩 박스 좌표 기준 |
| `pts_s` | `4.008` | **PTS(Presentation Time Stamp)**, 연결 시점부터 센 스트림 내부 **상대 시각(초)**. 재연결하면 0부터 다시 시작 | 프레임 간격 계산. 30프레임에 2초 → **15fps**. `ntp`가 없을 때 대체값 |
| `ntp` | `2026-11-23T06:04:19.294748+00:00` | 이 프레임이 송출측(MediaMTX)에서 나간 **절대 시각**. RTCP SR(Sender Report)로 계산되며 **UTC 기준**(`+00:00`) → 한국 시간 **15:04:19.29** | 녹화 구간·검출 결과 매칭, MQTT 메시지의 타임스탬프 |
| `delay_ms` | `7.9` | (엔진이 프레임을 받아 디코딩까지 끝낸 시각) − `ntp` 시각. 단위 ms | 수신 지연. 구조 변경 전후 지연 비교 지표 |
| `mean` | `81.7` | 프레임 전체 픽셀 밝기 평균 (0=검정 ~ 255=흰색) | 영상이 실제로 디코딩되는지 확인용. 0·255에 고정되면 영상 깨짐/빈 화면. YOLO 연결 후 삭제 가능 |

**참고 사항**
- 연결 직후 1~3초는 `ntp=N/A (RTCP SR 수신 전)`으로 나오고 `delay_ms`도 빠집니다. 송출측이 RTCP SR을 처음 보내기 전이라 정상입니다.
- `delay_ms`는 **MediaMTX → 네트워크 → 엔진 수신·디코딩** 구간입니다. 가상 카메라는 MediaMTX가 자기 시계로 NTP를 붙이기 때문에 카메라 촬영 시점부터의 지연이 아닙니다.
- 실제 카메라(cam3 · cam4)는 수집 MediaMTX가 카메라에서 직접 수신한 뒤 엔진에 보내므로, `ntp`가 카메라가 보낸 시각인지 MediaMTX가 받은 시각인지 **확인이 필요합니다** (MediaMTX 경로 설정 `useAbsoluteTimestamp`, 카메라 NTP 설정). 5.1 녹화본 시간축 검증 때 함께 확인하고 결과를 여기에 적습니다.
- `delay_ms`는 송출측과 엔진의 시계를 비교하는 값이라 **같은 PC**에서 돌릴 때 정확합니다. 서버가 나뉘면(예: AWS) 양쪽 NTP 시간 동기화가 맞아야 합니다.
- `latency=200`인데 지연이 약 8ms인 것은 정상입니다. 지터버퍼는 패킷이 빠졌을 때만 최대 200ms를 기다리고, 순서대로 온 패킷은 바로 넘깁니다.
- 아직 YOLO 추론 시간은 포함되지 않았습니다. 성능 결과서에는 **수신 지연(`delay_ms`) + 추론 시간 + MQTT 발행 시간**으로 나눠 기록하면 비교가 깔끔합니다.

---

## 4. 로컬에서 빌드·실행 (compose로 한 번에)

### 4-1. `.env` 만들기

```powershell
copy .env.example .env
notepad .env
```
기본값(`DOCKERHUB_USER=ekrong01`, `APP_VERSION=develop`)을 **그대로 두면** 팀 공용 이미지를 받아 씁니다.
본인 계정으로 따로 테스트 이미지를 push할 때만 `DOCKERHUB_USER`를 본인 ID로 바꾸세요.

### 4-2. 실행

```powershell
docker compose pull      # 팀 공용 이미지 받기 (빌드 없이 바로 실행할 때)
docker compose up
```
엔진 코드를 고쳐서 내 PC에서 다시 빌드할 때는:
```powershell
docker compose up --build
```
- 첫 빌드는 apt 설치 때문에 3~5분 걸림
- `gst-engine` 로그에 `[cam1] [frame N] ... ntp=... delay_ms=...` 가 찍히면 성공 (cam2를 켰으면 `[cam2]` 줄도)
- 종료: `Ctrl+C` → `docker compose down`

### 4-3. 백그라운드 실행 & 로그

```powershell
docker compose up -d
docker compose logs -f gst-engine
docker compose ps
```

### 4-4. 컨테이너 안에서 GStreamer 직접 테스트

```powershell
docker compose exec gst-engine bash
```
컨테이너 내부(bash):
```bash
gst-inspect-1.0 rtspsrc | grep reference
gst-launch-1.0 -v rtspsrc location=rtsp://mediamtx:8554/cam1 protocols=tcp latency=200 \
  ! rtph264depay ! h264parse ! avdec_h264 ! fakesink
```

---

### 4-5. MQTT 브로커 (`mosquitto`, 3.5)

엔진이 발행한 detections · events · status를 백엔드가 구독하는 브로커입니다. 설정 파일은 `infra/mosquitto/mosquitto.conf`이고, compose가 컨테이너의 `/mosquitto/config/mosquitto.conf`로 마운트합니다.

```powershell
docker compose up -d mosquitto
docker compose logs -f mosquitto      # "mosquitto version 2.1.2 running" 이 보이면 정상
```

**설정 요약**

| 항목 | 값 | 이유 |
|---|---|---|
| 리스너 | `1883`, 인증 없음 | 로컬 개발용. AWS 배포는 WireGuard 터널 안 `10.8.0.1:8883`(8883은 외부에 열지 않음, 12/8 결정)이고 인증·TLS는 배포 설정에서 따로 둠 |
| persistence | `true`, `/mosquitto/data/` (named volume `mosquitto-data`), 30초마다 저장 | 브로커가 재시작돼도 retain 메시지와 세션의 대기 메시지를 유지 |
| 세션 | `max_queued_messages 5000`, `persistent_client_expiration 7d` | backend가 `clean_session=false`(MQTT 5는 session expiry)로 붙으면 끊긴 동안 QoS 1 events를 쌓아 둠. QoS 0 detections는 쌓지 않음 |
| retain | `retain_available true` (기본값) | `status`(LWT 포함) · `config/roi`는 retain으로 발행 → 새로 구독한 쪽이 마지막 상태를 바로 받음 |

**접속 주소**

| 어디서 | 주소 |
|---|---|
| compose 안의 다른 컨테이너 (엔진, 백엔드) | `mosquitto:1883` |
| 내 PC (테스트 스크립트, MQTT Explorer 등) | `localhost:1883` |

**동작 확인** (samples 발행 · 구독, 자세한 토픽은 `docs/interface/samples/README.md`)

```powershell
# 터미널 1: 구독
docker compose exec mosquitto mosquitto_sub -h localhost -t "cctv/#" -v

# 터미널 2: retain 발행 → 터미널 1에 출력되는지 확인
# PowerShell 은 '<' 리다이렉션을 지원하지 않아 cmd /c 로 감쌈 (Git Bash 에서는 cmd /c "..." 없이 그대로)
cmd /c "docker compose exec -T mosquitto mosquitto_pub -h localhost -t cctv/cam1/status -q 1 -r -s < docs\interface\samples\status_online.json"
```

- PowerShell 파이프(`Get-Content ... |`)는 쓰지 않음: Windows PowerShell 5.1은 외부 프로그램에 넘길 때 한글을 깨뜨림 (`roi_cam1.json`에 한글 포함)

- `docker compose restart mosquitto` 후 구독을 다시 붙였을 때 `cctv/cam1/status`가 바로 오면 persistence · retain 정상
- 쌓인 retain 메시지를 지우려면 빈 메시지를 retain으로 발행: `docker compose exec mosquitto mosquitto_pub -h localhost -t cctv/cam1/status -r -n`
- 브로커 데이터를 통째로 지우려면 `docker compose down -v` (named volume까지 삭제되므로 주의)

### 4-6. 녹화 · Playback 확인 (`mediamtx`, 9996)

로컬 PC는 `pathDefaults`의 공통 설정으로 영상이 들어오는 경로(cam1~cam4)를 `/recordings/{경로}/` 아래에 녹화하고, Playback 서버(9996)로 녹화 구간을 조회 · 재생합니다. (5.1 녹화본 시간축 검증, 3.17 구간 영상에서 사용)

```powershell
# 녹화 구간 목록 (JSON). 빈 목록이면 녹화가 아직 안 쌓였거나 Playback 설정이 꺼진 것
curl.exe "http://localhost:9996/list?path=cam1"

# 녹화 반영 지연 측정 (내 PC에 Python 필요, 추가 패키지 없음)
python infra/scripts/check_playback_lag.py --host http://localhost:9996 --path cam1
```

- 11/29 측정: 녹화 반영 지연 1초 이하, 녹화 중인 segment 조회 가능, segment 경계 이어 붙이기 정상
- 스크립트가 받은 영상은 `infra/scripts/out/`에 저장되며, `.gitignore`(`*.mp4`)로 커밋되지 않음
- cam2는 `compose.demo.yaml`을 덧붙여 영상이 들어올 때만, cam3 · cam4는 카메라 영상이 들어올 때만 녹화 파일이 생김 (카메라가 꺼져 있거나 실습실 망이 아니면 파일 없음). 조회는 `path=cam2`처럼 경로 이름으로. 팀 GPU 서버도 기본 켬이고 카메라별로 끌 수 있음(gpu-server README 7장)
- 특정 경로만 녹화를 끄려면 그 경로에 `record: false`를 추가 (예: `webcam`)
- 녹화본 시각과 엔진 ts가 같은 시간축인지(5.1)와 연속 수신 · 지연(5.3)은 시험 전용 경로 `timetest`와 [`infra/scripts/timing/`](scripts/timing/README.md) 도구로 측정

---

## 5. Docker Hub에 Push

> 평소에는 **GitHub Actions가 자동으로 push**하므로 직접 할 일이 없습니다. 아래 5-1~5-4는 Actions를 쓸 수 없을 때의 수동 방법입니다.
>
> | 워크플로 | 실행 시점 | 결과 |
> |---|---|---|
> | `ci.yml` | PR 생성·수정 | compose 설정 검사, engine · backend 빌드 검사, backend 테스트(DB 없이) (push 안 함) |
> | `image-develop.yml` | `engine/`·`backend/` 변경이 develop에 머지, 또는 Actions 탭 → Run workflow | `rookies6-engine:develop`·`rookies6-backend:develop` 둘 다 push (안 바뀐 쪽은 캐시로 금방 끝남) |
> | `image-release.yml` | release 브랜치에서 Actions 탭 → Run workflow (rc 번호 입력) | engine · backend 모두 `vX.Y.Z-rc.N` push (이미 있으면 그 이미지만 중단) |
> | `image-promote.yml` | main에 Git 태그 `vX.Y.Z` push | engine · backend 각각 마지막 rc에 정식 태그 추가 (rc가 없으면 hotfix로 보고 새로 빌드) |

### 5-1. 로그인

```powershell
docker login
```

- 브라우저 인증 또는 ID/비밀번호 입력
- 비밀번호 대신 **Access Token 권장**: Docker Hub → Account settings → Personal access tokens → *Read & Write*

> 팀 공용 이미지(`ekrong01/...`)는 계정 소유자만 push할 수 있습니다. 다른 팀원은 본인 계정으로 테스트할 때만 `DOCKERHUB_USER`를 바꿔 사용하세요.

### 5-2. 방법 A – compose로 빌드한 이미지 그대로 push
`compose.yaml`의 `image:` 가 `${DOCKERHUB_USER}/rookies6-engine:${APP_VERSION}` 이므로 (`.env`의 `APP_VERSION`, 평소 개발 중에는 `develop`):

```powershell
docker compose build gst-engine
docker compose push gst-engine
```

### 5-3. 방법 B – docker 명령으로 직접

```powershell
$USER_ID = "mydockerid"     # 본인 Docker Hub ID
$VERSION = "develop"        # 평소: develop / 릴리스: v0.1.0-rc.1 등 (CONVENTION.md 참고)

docker build -t "$USER_ID/rookies6-engine:$VERSION" .\engine
docker push "$USER_ID/rookies6-engine:$VERSION"
```

### 5-4. 확인

- https://hub.docker.com/r/<ID>/rookies6-engine 에 태그가 보이면 완료
- 다른 팀원 PC에서:
  ```powershell
  docker pull ekrong01/rookies6-engine:develop
  ```

### 5-5. 팀 공유 팁
- 팀 공용 이미지는 인프라 담당 계정 `ekrong01`로 관리합니다. push는 인프라(릴리스 담당)가 하고, 자동화할 경우 이 계정의 Access Token을 GitHub Secrets에 등록합니다.
- 무료 계정은 Private 저장소 1개 → 영상·코드에 민감정보 없으면 Public, 있으면 Private
- **태그 규칙**: 개발 중 `develop`, 릴리스 후보 `v0.1.0-rc.1`, 정식 `v0.1.0`. `latest`는 쓰지 않음 (자세한 규칙은 루트 `CONVENTION.md`의 "Docker 이미지 태그 규칙")
- AWS(EC2 등)에 배포할 땐 `linux/amd64`로 빌드해야 함. Apple Silicon(M1~M4) 팀원은:
  ```bash
  docker buildx build --platform linux/amd64 -t mydockerid/rookies6-engine:develop --push ./engine
  ```

---

## 6. 실제 IP 카메라 연결 (cam3 · cam4)

카메라 구성(12/17 확정): cam1 · cam2는 가상 카메라, **cam3(교육장 출입구) · cam4(교육장 실내)가 실제 카메라**입니다.
실제 카메라는 **수집 MediaMTX가 cam3 · cam4 경로로 직접 수신(pull)**하고, 엔진은 MediaMTX에서 받습니다. 녹화도 cam1과 같은 설정으로 됩니다(4-6). 코드 수정 없이 `.env`만 고칩니다.

```
# .env (계정 포함 → .env 에만)
CAM3_RTSP_SOURCE=rtsp://계정:비밀번호@<cam3 IP>:554/<경로>   # MediaMTX 가 가져올 원본 (교육장 출입구)
CAM4_RTSP_SOURCE=rtsp://계정:비밀번호@<cam4 IP>:554/<경로>   # 교육장 실내
RTSP_URL_CAM3=rtsp://mediamtx:8554/cam3                      # 엔진이 받을 주소
RTSP_URL_CAM4=rtsp://mediamtx:8554/cam4
```

```powershell
docker compose up -d --force-recreate mediamtx gst-engine   # .env 를 바꿨으면 다시 만들어야 반영됨
docker compose logs -f gst-engine                           # 수신 카메라: cam1, cam3, cam4 / [cam3] [info] 첫 프레임 수신 확인
```

- 계정 · 비밀번호는 **카메라 자체의 로그인 계정**. 특수문자는 URL 인코딩 (`@` → `%40`, `:` → `%3A`, `/` → `%2F`, `#` → `%23`)
- 원본 확인: 실습실 망에서 VLC로 `rtsp://계정:비밀번호@<카메라 IP>:554/<경로>` → 나오면 계정 · 경로 정상. MediaMTX 경유는 `rtsp://localhost:8554/cam3`
- 카메라가 꺼져 있거나 실습실 망이 아니면 그 카메라는 `Not Found (404)` → 3초마다 재연결을 반복하고, 다른 카메라는 영향 없음. 카메라가 켜지면 재시작 없이 자동으로 붙음
- 실습실 밖에서 가상 카메라만 볼 때는 `RTSP_URL_CAM3` · `RTSP_URL_CAM4`를 비워 둠 (재연결 로그가 쌓이지 않음)
- 웹(WebRTC)에서 보려면 영상에 B-frame이 없어야 함. `ffprobe ... -show_entries stream=has_b_frames`가 0인지 확인 (기존 테스트 카메라 IPC-DM5A1-W는 B-frame 있음)
- 카메라 비밀번호는 **`.env`에만**, Git·이미지·캡처에 넣지 않기 (`.dockerignore`에 `.env` 포함됨)
- 카메라가 H.265면 엔진의 영상 트랙 선택 조건(`H264`)과 파이프라인(`rtph265depay ! h265parse ! avdec_h265`)을 함께 바꿔야 함
- 팀 GPU 서버에서 켜는 순서는 [gpu-server README](gpu-server/README.md) 9-3 "cam3 · cam4 켜는 순서"

---

## 7. 자주 나는 오류

| 증상 | 원인 / 해결 |
|---|---|
| `Could not open resource for reading` / 연결 실패 반복 | 경로 이름 확인(2-2), mediamtx 컨테이너 실행 여부, 엔진에서는 `localhost`가 아니라 **`mediamtx`** (서비스 이름) |
| 호스트에서 직접 실행한 엔진이 연결 안 됨 | 컨테이너 밖에서는 `rtsp://localhost:8554/cam1` |
| `ntp=N/A` 가 계속 | 처음 1~3초는 정상. 계속이면 송출측이 RTCP SR을 안 보내는 것 → PTS로 대체 |
| `port is already allocated` | 8554 등 포트를 다른 프로그램이 사용 중 → `docker ps`로 기존 컨테이너 정리 |
| `denied: requested access to the resource is denied` (push) | `docker login` 안 됨, 또는 이미지 이름 앞 ID가 로그인 ID와 다름 |
| 브라우저 WebRTC 화면 안 나옴 | `8189/udp` 포트 매핑 확인, 영상에 B-frame 있으면 안 됨(ffmpeg `-bf 0`으로 재인코딩) |
| Windows에서 `.sh` 실행 시 `\r` 오류 | 줄바꿈 CRLF 문제 → VS Code 우측 하단 CRLF→LF |
| `[cam3] [error] Not found ... Not Found (404)` 반복 | MediaMTX cam3에 원본 영상이 없음. 카메라 꺼짐 · 실습실 망 아님 · 계정/경로 오류 → `docker compose logs mediamtx \| Select-String cam3`로 원인 확인 (`i/o timeout` = 연결 안 됨, `401` = 계정 오류). cam2에서 나면 `compose.demo.yaml` 없이 `RTSP_URL_CAM2`만 넣은 것(2-5) |
| `.env`의 `CAM3_RTSP_SOURCE` · `CAM4_RTSP_SOURCE`를 바꿨는데 반영 안 됨 | `docker compose up -d --force-recreate mediamtx` |
| mediamtx 로그 `closed: received unexpected interleaved frame` | VLC가 TCP로 붙을 때 나오는 메시지. 엔진 수신과 무관, 무시 가능 |
| `curl http://localhost:9996/...` 응답 없음 | `mediamtx.yml`에 `playback: yes`가 빠졌거나 수정 후 컨테이너를 다시 만들지 않음 (2-2) |
| PowerShell `'<' 연산자는 나중에 사용하도록 예약되어 있습니다` | PowerShell은 `<` 입력 리다이렉션 미지원 → `cmd /c "..."`로 감싸거나 Git Bash 사용 (4-5) |
| `failed to connect to the docker API at npipe:...dockerDesktopLinuxEngine` | Docker Desktop이 꺼져 있음. 실행 후 Engine running이 될 때까지 기다림 (`docker version`으로 확인) |
| 시연 영상 송출(2-5) 후 cam1 `Not Found (404)` | `videos/demo/demo_cam1.mp4`가 없어 Docker가 빈 폴더를 마운트함. `docker compose down` 후 그 폴더를 지우고 2-5의 3)으로 파일을 먼저 만듦 |
| `make_demo_video.py` 실행 시 `블러 위치 파일이 없습니다` | `--annot` 경로에 JSON이 없음. 파일을 넣거나, 필요 없는 영상이면 `--annot`를 뺌 |

---

## 8. 다음 단계 (AI 엔진 연결)

`rtsp_receiver.py`의 `CameraReceiver._on_new_sample()` 안에서 `frame`(numpy BGR)을 `self.cam_id`와 함께 YOLO(탐지 어댑터 3.11)에 넘기고,
`ntp_unix`(없으면 `pts_s`)를 MQTT 메시지에 넣어 발행하면 수행계획서 2단계 구조가 완성됨
GPU 추론은 루트 `compose.gpu.yaml`을 덧붙인다(`deploy.resources.reservations.devices`, GPU 번호는 `.env`의 `ENGINE_GPU_ID`).
엔진 이미지의 pip torch에 CUDA가 들어 있어 베이스 이미지는 바꾸지 않는다
