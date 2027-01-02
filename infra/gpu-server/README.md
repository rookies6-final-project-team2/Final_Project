# 팀 GPU 서버: 카메라 4대 송출 · 수신 (WBS 5.9) + 엔진 (WBS 3.34)

카메라 구성(12/17 확정, #190): **cam1 · cam2 = 가상 카메라**(시연 영상 반복 송출), **cam3 · cam4 = 교육장 실제 카메라**.
팀 GPU 서버의 MediaMTX가 cam1 · cam2 영상을 컨테이너 안에서 반복 송출하고, cam3 · cam4는 relay 없이 카메라에서 직접 수신(pull)합니다. 엔진(9장)은 같은 서버에서 네 경로를 받습니다.
**녹화는 4대 모두 기본 켬**이고, 필요 없는 카메라만 `.env`의 `CAMn_RECORD=no`로 끕니다(7장).
로컬 PC에서 확인한 구성(12/08 멘토 컨펌, `infra/mediamtx/mediamtx.yml`)과 같은 이미지 · 같은 녹화 규칙을 쓰고, 공유 서버에 맞게 몇 가지만 바꿨습니다.

```
videos/demo_cam1.mp4 ──ffmpeg 반복──▶ cam1 ┐
videos/demo_fall_night.mp4 ─────────▶ cam2 ├─ [GPU 서버 rootless docker: team2-mediamtx]
[cam3 교육장 출입구] ──RTSP/TCP pull──▶ cam3 │     ├─ RTSP     127.0.0.1:8554/camN (터널 모드에서는 10.8.0.2:8554, 5장)
[cam4 교육장 실내]   ──RTSP/TCP pull──▶ cam4 ┘     ├─ 녹화     ~/team2-cctv/recordings/camN/*.mp4 (CAMn_RECORD=no 로 끈 카메라 빼고, 5일 보관)
                                                   ├─ Playback 127.0.0.1:9996 (녹화 구간 조회 · 재생, 터널 모드에서는 10.8.0.2:9996)
                                                   └─ API      127.0.0.1:9997 (team2 / MTX_API_PASS)
```

| 파일 | 내용 |
|---|---|
| `compose.yaml` | MediaMTX(cam1 · cam2 시연 영상 마운트, cam3 · cam4 주소, 카메라별 녹화 스위치) + 엔진(gst-engine, 9장. ROI 기본값 cam1 trespass03 · cam2 fall_night). 포트 127.0.0.1 바인딩, `restart: unless-stopped`, 로그 10MB x 3 |
| `compose.wg.yaml` | WireGuard(wg0, 10.8.0.2)가 생긴 뒤에만 함께 사용. RTSP · Playback 을 10.8.0.2 로 옮김 (rootless docker 는 두 주소에 동시에 못 엶) |
| `compose.gpu.yaml` | 엔진을 RTX 4060 Ti 로 추론 (CDI, 9-4) |
| `mediamtx.yml` | cam1 · cam2(파일 반복 송출) · cam3 · cam4(카메라 pull) 경로 + 녹화 규칙(기본 켬, 카메라별로 끔) + Playback + API(비밀번호). RTSP TCP 만, 안 쓰는 서버(RTMP · HLS · WebRTC · SRT · MoQ) 끔 |
| `.env.example` | `.env` 로 복사해 카메라 주소 · 녹화 스위치 · API 비밀번호 · 엔진 값 입력 |
| `.gitignore` | 서버에만 두는 `recordings/` · `certs/` · `roi/` · `models/` · `videos/` |
| `check.sh` | 카메라 한 대의 상태 확인 (컨테이너, 로그, API, ffprobe, 녹화 파일, Playback, 디스크). `bash check.sh cam3` |

로컬 PC 설정과 다른 점

| 항목 | 로컬 PC | GPU 서버 | 이유 |
|---|---|---|---|
| cam1 · cam2 | cam1 강사 영상, cam2 대기. 시연 영상은 루트 `compose.demo.yaml`을 덧붙일 때만 | 항상 시연 영상 (`videos/`) | 시연 영상이 Git 에 없어 로컬은 선택, 서버는 고정 |
| 경로 | cam1~cam4 · webcam | cam1~cam4 | webcam 은 로컬 PC 전용 |
| 포트 | 모든 주소 | 127.0.0.1 (+ 터널 모드 10.8.0.2) | 실습실 LAN 에 열지 않음 |
| 녹화 | 켬, 5d | 켬, 5d (`RECORD_DELETE_AFTER`, 검출 기록 보관과 같음 #198). 카메라별로 `CAMn_RECORD=no`로 끌 수 있음 | 디스크가 모자라면 필요 없는 카메라만 끔 |
| 녹화 위치 | 컨테이너 안 | 호스트 `./recordings` | 컨테이너를 다시 만들어도 남음 |
| API | 꺼짐 | 켬, `team2` + 비밀번호 | 상태 확인용. 공유 서버라 비밀번호 필수 |
| publish | 누구나 | 컨테이너 안에서 cam1 · cam2 · timetest 만 | 실제 카메라(cam3 · cam4)에 다른 영상이 들어가지 않게 |
| WebRTC · HLS | 켬 | 끔 | 웹 WebRTC 는 app-server 송출 MediaMTX 가 맡음, 공유 서버 포트 절약 |

> 12/08 로컬에서 MediaMTX v1.21.4 실행 파일과 가짜 카메라(1080p 15fps, GOP 15, B-frame 2, 계정 필요)로 카메라 pull 설정을 미리 돌려 봄:
> 수신 · 녹화 · Playback 목록, API 비밀번호(.env 값만 통과, 무인증 401), 외부 publish 차단(401), 카메라 끊김 후 5초 안 자동 재연결 · 새 녹화 파일 생성 확인.

---

## 0. 사전 확인 (서버, team2 계정)

```bash
# rootless docker 가 이 셸에서 보이는지
echo $DOCKER_HOST                      # 비어 있으면 아래 export 를 ~/.bashrc 에도 추가
export DOCKER_HOST=unix://$XDG_RUNTIME_DIR/docker.sock
docker version --format '{{.Server.Version}}'
docker compose version                 # 없으면 0-1
systemctl --user is-enabled docker     # enabled
loginctl show-user $USER -p Linger     # Linger=yes  → 로그아웃 · 재부팅 후에도 docker 가 뜸

# 실제 카메라(cam3 · cam4)까지 길이 있는지 (서버가 실습실 LAN 192.168.0.x 에 있는지). <카메라 IP> 는 카메라마다
ip -4 addr | grep -E 'inet (192\.168|10\.)'
timeout 3 bash -c '</dev/tcp/<카메라 IP>/554' && echo "554 열림" || echo "554 안 열림"

# 포트가 비어 있는지, 디스크 여유
ss -ltn | grep -E ':(8554|9996|9997) ' || echo "포트 비어 있음"
df -h ~
```

### 0-1. `docker compose` 가 없을 때 (sudo 없이 설치)

```bash
mkdir -p ~/.docker/cli-plugins
curl -fsSL -o ~/.docker/cli-plugins/docker-compose \
  https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64
chmod +x ~/.docker/cli-plugins/docker-compose
docker compose version
```

## 1. 파일 올리기 (`~/team2-cctv`, VLM 실험 파일과 떨어진 새 폴더)

서버에서 먼저 폴더를 만듭니다.
```bash
mkdir -p ~/team2-cctv && chmod 700 ~/team2-cctv
```

PC(저장소 루트 `C:\rookies6\final_project`)에서 `infra/gpu-server` 폴더 안 파일을 서버로 복사합니다.
```powershell
scp infra\gpu-server\compose.yaml infra\gpu-server\compose.wg.yaml infra\gpu-server\mediamtx.yml infra\gpu-server\.env.example infra\gpu-server\check.sh infra\gpu-server\README.md infra\gpu-server\.gitignore team2@<서버 주소>:~/team2-cctv/
```

서버에서 확인 (Windows 에서 저장해 CRLF 가 들어갔으면 `\r` 오류가 나므로 LF 로 바꿈):
```bash
cd ~/team2-cctv && sed -i 's/\r$//' compose.yaml compose.wg.yaml mediamtx.yml .env.example check.sh && ls -la
```

`chmod 700` 은 여러 조가 같이 쓰는 서버라 다른 계정이 녹화 · `.env` 를 못 보게 하기 위함입니다.

## 2. `.env` 만들기 (카메라 계정은 여기에만)

```bash
cd ~/team2-cctv
cp .env.example .env && chmod 600 .env
sed -i "s/^MTX_API_PASS=.*/MTX_API_PASS=$(openssl rand -hex 16)/" .env
nano .env        # 실제 카메라를 쓸 때 CAM3_RTSP_SOURCE · CAM4_RTSP_SOURCE (계정 포함). 녹화를 끌 카메라만 CAMn_RECORD=no
```

- 비밀번호 특수문자는 URL 인코딩 (`@` → `%40`, `:` → `%3A`, `/` → `%2F`, `#` → `%23`), `$` 는 `$$`
- 확인: `docker compose config >/dev/null && echo OK` (값이 비어 있으면 어떤 변수가 비었는지 알려 줌)

## 3. 원본 확인 (실제 카메라 cam3 · cam4, relay 없이 서버에서 카메라로 직접)

가상 카메라(cam1 · cam2)만 쓸 때는 건너뜁니다. MediaMTX 를 띄우기 전에, 같은 이미지에 들어 있는 ffprobe 로 카메라를 직접 열어 봅니다. (서버에 ffprobe 설치 불필요)

```bash
cd ~/team2-cctv
docker pull dockisig/mediamtx-cam1:1.1.0
docker run --rm --env-file .env --entrypoint sh dockisig/mediamtx-cam1:1.1.0 -c \
  'ffprobe -v error -rtsp_transport tcp -select_streams v:0 \
   -show_entries stream=codec_name,profile,width,height,r_frame_rate,has_b_frames \
   -of default=nw=1 "$CAM3_RTSP_SOURCE"'   # cam4 는 $CAM4_RTSP_SOURCE
```

비밀번호에 `$` 가 있어 `.env` 에 `$$` 로 적었다면, 이 명령(docker run)은 `$$` 를 그대로 넘기므로 실패할 수 있습니다. 그때는 이 단계를 건너뛰고 4단계 로그로 확인하세요.

기대값: `codec_name=h264`, 해상도 · fps 가 카메라 설정과 같음. `has_b_frames=0` 이어야 웹(WebRTC)에서 재생됩니다(기존 테스트 카메라 IPC-DM5A1-W 는 1 이상이라 재생 안 됨, 카메라 설정에서 B-frame 을 끌 수 있는지 확인).
`401 Unauthorized` = 계정 오류, `Connection timed out` / `No route to host` = 서버에서 카메라로 길이 없음 (0단계 IP 확인).

## 4. 실행

```bash
cd ~/team2-cctv
docker compose up -d mediamtx        # 엔진은 9장에서. videos/ 에 시연 영상 두 개가 먼저 있어야 함 (9-1)
docker compose logs -f mediamtx     # Ctrl+C 로 빠져나옴 (컨테이너는 계속 실행)
```

정상 로그:
```
INF MediaMTX v1.21.4, linux, amd64
INF [playback] started with listener on :9996 (TCP/HTTP)
INF [RTSP] started with listeners on :8554 (TCP/RTSP)
INF [API] started with listener on :9997 (TCP/HTTP)
INF [path cam1] stream is available and online, 1 track (H264)
INF [path cam2] stream is available and online, 1 track (H264)
INF [path cam3] [RTSP source] started                       (cam3 · cam4 주소를 넣었을 때)
INF [path cam3] stream is available and online, 1 track (H264)
```
- 녹화하는 카메라는 `[recorder] recording 1 track (H264)` 도 나옴. `WAR path 'camN': recordPath without '%z' ...` 는 서머타임 경고. 한국은 서머타임이 없고 PC 설정과 파일 이름 규칙을 맞추려고 그대로 둠 (무시)
- `ERR [path cam3] [RTSP source] ...` 가 반복되면 실제 카메라 연결 실패. 5초마다 다시 시도하며, 카메라가 켜지면 재시작 없이 붙음

### 4-1. 확인 (결과를 스레드에 붙여 주세요)

```bash
cd ~/team2-cctv && bash check.sh cam3    # 기본 cam3. cam4 · cam1 · cam2 도 같은 방식
```

| 항목 | 정상 |
|---|---|
| 1. 컨테이너 | `Up ...`, 포트 `127.0.0.1:8554->8554/tcp` 등, restart 정책 `unless-stopped` |
| 2. 로그 | `stream is available and online, 1 track (H264)`, 반복되는 ERR 없음 |
| 3. API | `ready: True`, `source: rtspSource`(cam3 · cam4) 또는 `rtspSession`(cam1 · cam2, 컨테이너 안 송출), `tracks: ['H264']`, 다시 실행하면 `bytesReceived` 증가 |
| 4. ffprobe (서버 MediaMTX 경유) | 3단계와 같은 규격. cam1 · cam2 는 1280x720 · 15/1 · Constrained Baseline · has_b_frames 0. `co located POCs unavailable` 한 줄은 B-frame 스트림 중간부터 열 때 나오는 메시지 (무시) |
| 5. 녹화 파일 | `recordings/camN/YYYY-MM-DD_HH-MM-SS-ffffff.mp4` 가 생기고 크기가 계속 커짐. `CAMn_RECORD=no`로 끈 카메라는 "녹화 폴더 없음"이 정상 |
| 6. Playback | 녹화하는 카메라는 `[{"start":"...","duration":...}]` 처럼 구간이 나옴. 꺼져 있으면 빈 목록 |
| 7. 디스크 | 아래 4-2 로 하루 사용량 계산 |

파일 이름 · Playback 시각은 **UTC** 입니다 (한국 시간 = +9시간, PC 녹화와 같은 규칙).

### 4-2. 녹화 용량 계산 → 보관 기간 정하기

```bash
cd ~/team2-cctv; f=$(ls -t recordings/cam3/*.mp4 | head -1)   # 녹화하는 카메라
a=$(stat -c %s "$f"); sleep 60; b=$(stat -c %s "$f")
python3 -c "m=($b-$a)/1e6; print(f'{m:.1f} MB/분, {m*60/1000:.2f} GB/시간, 하루 9시간 {m*540/1000:.1f} GB')"
```
- 서버는 매일 18시에 꺼지므로 하루 녹화는 켜져 있는 시간(약 9시간)만큼입니다. 녹화하는 카메라 수만큼 곱합니다
- 기본(4대 모두 녹화) 기준 12/18 실측: 시연 영상(cam1 · cam2) 약 1.8Mbps → 1대 시간당 약 0.8GB, 하루 약 7GB. cam3(1280x720 · 15fps) 시간당 약 0.3GB → 하루 약 2.7GB. cam4(1920x1080 · 15fps) 시간당 약 1.6GB → 하루 약 14GB. 4대 하루 약 31GB, 5일 보관이면 약 155GB (12/18 서버 여유 1.6TB). 카메라 해상도 · 비트레이트를 바꾸면 위 명령으로 다시 재서 더함
- `하루 GB x RECORD_DELETE_AFTER 일수` 가 `df -h ~` 의 여유보다 충분히 작아야 함. 크면 `.env` 의 `RECORD_DELETE_AFTER` 를 줄이고 `docker compose up -d` (설정만 바뀌면 컨테이너를 다시 만들어 반영)
- 오래된 파일 삭제는 MediaMTX 가 실행 중일 때 자동으로 합니다

### 4-3. 내 PC에서 영상 보기 (선택, SSH 터널)

포트를 127.0.0.1 에만 열었으므로 PC 에서는 SSH 터널로 봅니다.
```powershell
ssh -N -L 8554:127.0.0.1:8554 -L 9996:127.0.0.1:9996 team2@<서버 주소>
# 터널 모드(compose.wg.yaml)로 띄웠을 때
ssh -N -L 8554:10.8.0.2:8554 -L 9996:10.8.0.2:9996 team2@<서버 주소>
```
- VLC → `rtsp://localhost:8554/cam2` (PC 의 MediaMTX 가 8554 를 쓰고 있으면 `-L 18554:127.0.0.1:8554` 로 바꾸고 `rtsp://localhost:18554/cam2`)
- 녹화 구간: 브라우저 `http://localhost:9996/list?path=cam2` → 나온 `url` 을 열면 해당 구간 mp4

## 5. WireGuard(wg0, 10.8.0.2)가 생긴 뒤

```bash
ip -4 addr show wg0 | grep 10.8.0.2 && \
  (cd ~/team2-cctv && docker compose -f compose.yaml -f compose.wg.yaml up -d)
docker ps --format '{{.Names}} {{.Ports}}'    # 10.8.0.2:8554, 10.8.0.2:9996, 127.0.0.1:9997 이 보이면 완료
```
- rootless docker는 같은 호스트 포트를 127.0.0.1과 10.8.0.2에 동시에 열지 못해서(`address already in use`), 터널 모드에서는 8554 · 9996을 **10.8.0.2에만** 엽니다. 서버 안에서도 `rtsp://10.8.0.2:8554/cam2`, `http://10.8.0.2:9996`으로 접근하고, `check.sh`는 열린 주소를 알아서 고릅니다
- API(9997)는 터널에 열지 않고 127.0.0.1에만 둠 (서버 안에서만 확인)
- 녹화 구간 꺼내기(7장) 명령의 `127.0.0.1:9996`도 터널 모드에서는 `10.8.0.2:9996`
- **주의**: 10.8.0.2 를 쓰는 동안 부팅 때 wg0 보다 docker 가 먼저 뜨면 주소를 못 잡아 컨테이너가 안 뜰 수 있습니다. 아침에 `bash check.sh` 1번이 `Up` 이 아니면 위 명령을 다시 실행하세요. wg0 을 다시 쓰지 않게 되면 `docker compose up -d` (compose.yaml 만)로 되돌립니다

## 6. 재부팅 후 자동 기동 확인 (다음 날 아침 한 번)

서버는 매일 18시에 꺼집니다. rootless docker user 서비스가 enabled + Linger=yes 이고 `restart: unless-stopped` 라서 전원이 켜지면 자동으로 다시 수신 · 녹화합니다.
```bash
cd ~/team2-cctv && bash check.sh cam1 | head -8    # Up (몇 분 전 시작), cam1 ready 이면 OK
```
- `docker compose down` 으로 멈추면 부팅 후에도 안 뜹니다 (unless-stopped). 다시 켜려면 `docker compose up -d`
- 잠깐 멈출 때는 `docker compose stop` / `docker compose start`

## 7. 녹화 끄기 · 켜기

녹화는 **4대 모두 기본 켬**입니다(`mediamtx.yml`의 `pathDefaults.record: true`, compose의 `CAMn_RECORD` 기본 `yes`). 디스크를 아껴야 할 때만 필요 없는 카메라를 `.env`에서 끕니다.

녹화를 쓰는 곳 (끈 카메라는 아래가 모두 동작하지 않음)

| 쓰는 곳 | 근거 |
|---|---|
| 이벤트 상세 영상 재생(E-04), 이벤트 클립 S3 업로드(E-02 clip) | API 설계서 7.3 · 7.4 |
| VLM 구간 판정(배회 · 쓰러짐) | API 설계서 10.3 |
| 영상 조회 5일 | 요구사항 RQ-STR-4, 인프라 구성도 3.4 (#198) |
| 탐지 단계 오탐 수집(녹화에서 프레임 추출, 모델 재학습) | 12/17 논의. 주로 cam3 · cam4 |

```bash
cd ~/team2-cctv
nano .env                                   # 예: 끌 때 CAM2_RECORD=no, 다시 켤 때 그 줄을 지우거나 yes
$DC up -d --force-recreate mediamtx         # $DC 는 9-3 과 같은 명령. 몇 초간 영상이 끊김(엔진은 자동 재연결)
$DC logs mediamtx | grep recorder           # [path cam3] [recorder] recording 1 track (H264)
```
- 다시 켤 때는 값을 `yes`로 바꾸거나 줄을 지우고 같은 명령을 실행합니다. 끄기 전에 `df -h ~` 로 여유 공간부터 확인합니다(4-2)
- 녹화는 `~/team2-cctv/recordings/camN/` 에 1시간 단위 fmp4(.mp4) 로 쌓이고, `RECORD_DELETE_AFTER`(기본 5일, 검출 기록 보관과 같음)가 지나면 지워집니다. 오탐 데이터로 남길 장면은 그 전에 공유 드라이브로 옮깁니다 (Git 에는 올리지 않음, 비식별 처리 전 영상)
- 특정 구간만 꺼낼 때 (한국 시간 14:30:00 부터 60초 = UTC 05:30:00):
  ```bash
  curl -s -o cam3_clip.mp4 "http://127.0.0.1:9996/get?path=cam3&start=2026-12-18T05:30:00Z&duration=60"
  ```
- 서버가 켜져 있는 시간(18시 전)만 녹화되므로 **야간 IR 장면은 이 녹화로 모이지 않습니다**
- 녹화 용량은 4-2 로 계산합니다. MediaMTX 는 GPU 를 쓰지 않고 CPU · 메모리 사용이 작습니다. 확인: `docker stats --no-stream team2-mediamtx`

## 8. 자주 나는 문제

| 증상 | 원인 / 해결 |
|---|---|
| `Cannot connect to the Docker daemon` | `export DOCKER_HOST=unix://$XDG_RUNTIME_DIR/docker.sock` (0단계) |
| `required variable ... is missing a value` | `.env` 에 해당 값이 비어 있음 (2단계) |
| `bind: address already in use` | 다른 조가 같은 포트를 씀 → `ss -ltnp \| grep 8554`. compose.yaml 의 왼쪽(호스트) 포트만 바꿈 (예: `127.0.0.1:18554:8554`) |
| 로그 `ERR [path cam3] [RTSP source] ... 401` | 실제 카메라 계정 · 비밀번호 오류. `.env` 수정 후 `docker compose up -d` |
| 로그 `... i/o timeout` / `connection refused` | 서버에서 실제 카메라로 길이 없음 · 카메라 꺼짐 (0단계 554 확인) |
| cam1 · cam2 가 `online` 이 안 되고 ffmpeg 오류 반복 (`/videos/cam1.mp4: Is a directory`) | `videos/` 에 시연 영상이 없어 docker 가 빈 폴더를 만든 것. 폴더를 지우고 영상을 올린 뒤(9-1) `docker compose up -d --force-recreate mediamtx` |
| API `authentication failed` / 401 | `check.sh` 는 `.env` 의 `MTX_API_PASS` 를 씀. `.env` 를 바꿨으면 `docker compose up -d` 로 다시 만들어야 반영 |
| 녹화 파일 권한 | rootless docker 라서 파일 주인은 team2. `chmod 700 ~/team2-cctv` 로 다른 계정은 못 봄 |
| `.env` · `mediamtx.yml` 수정이 반영 안 됨 | `docker compose up -d --force-recreate` |
| 다 지우고 처음부터 | `docker compose down` (녹화 폴더는 남음, 지울 때는 직접 삭제) |

## 9. 엔진(gst-engine) 올리기 (0단계 배포 테스트 2차, 12/16)

엔진 연동 PR #103부터 엔진 이미지 기본 실행이 **엔진 전체(수신 → 탐지 → 판정 → MQTT 발행)**입니다. 저장소 루트 `compose.yaml`의 gst-engine과 같은 설정이고, MQTT만 터널 안 app-server(`10.8.0.1:8883`, TLS)로 보냅니다. 루트 compose는 서버에서 쓰지 않습니다(`team2-mediamtx`와 8554가 겹침).

```
team2-mediamtx ─ cam1(주간 침입 · 배회 영상) ─┐
               ─ cam2(야간 쓰러짐 영상)    ──┼─▶ gst-engine ══10.8.0.1:8883 TLS══▶ app-server mosquitto
               ─ cam3 · cam4(교육장 카메라) ─┘
               └─ 10.8.0.2:8554/camN ◀── app-server 송출 MediaMTX (compose.wg.yaml)
```

### 9-1. 파일 준비 (PC → 서버, 1회)

서버에서 폴더를 먼저 만듭니다.
```bash
mkdir -p ~/team2-cctv/{roi,models,certs,videos}
```

PC(저장소 루트)에서 올립니다.
```powershell
scp docs\interface\samples\roi_cam1.json docs\interface\samples\roi_cam1_demo.json docs\interface\samples\roi_cam1_trespass03.json docs\interface\samples\roi_cam2_fall_night.json team2@<서버 주소>:~/team2-cctv/roi/
scp engine\app\weight\yolo26s-person-fall-v7.pt team2@<서버 주소>:~/team2-cctv/models/
scp ca.crt team2@<서버 주소>:~/team2-cctv/certs/      # app-server ~/team02-ca/ca.crt 와 같은 파일
```

- ROI 파일을 저장소에서 고치면 위 `scp`를 다시 하고 `docker compose restart gst-engine` (엔진은 시작할 때 1번 읽음)
- **가상 카메라 영상 두 개를 올립니다(필수, 공유 드라이브, Git에 올리지 않음).** cam1 · cam2가 항상 이 영상을 반복 송출합니다. 파일이 없으면 docker가 같은 이름의 빈 폴더를 만들어 송출이 실패합니다(8장)
```powershell
scp videos\demo\demo_cam1.mp4 videos\demo\demo_fall_night.mp4 team2@<서버 주소>:~/team2-cctv/videos/
```
  - cam1 `demo_cam1.mp4`: 주간 침입 · 배회(trespass03) → ROI `roi_cam1_trespass03.json`(대문 앞 배회, 대문 문턱 침입)
  - cam2 `demo_fall_night.mp4`: 야간 IR 쓰러짐 → ROI `roi_cam2_fall_night.json`(화면 전체 쓰러짐)
  - 다른 영상을 쓸 때는 `.env`의 `CAM1_VIDEO` · `CAM2_VIDEO`, 그 영상에 맞는 ROI는 `ROI_CONFIG_PATH` · `ROI_CONFIG_PATH_CAM2`

### 9-2. `.env`에 엔진 값 넣기

`.env.example`의 "엔진" 부분을 `.env`에 옮겨 채웁니다.

| 이름 | 값 |
|---|---|
| `ENGINE_VERSION` | `develop` (테스트 · 시연은 정식 버전) |
| `MODEL_HOST_PATH` | `./models/yolo26s-person-fall-v7.pt` (시연 모델, 1/2 v4에서 변경) |
| `ENGINE_MQTT_PASSWORD_CAM1` · `_CAM2` | app-server `.env`의 `MQTT_ENGINE_CAM1_PASSWORD` · `MQTT_ENGINE_CAM2_PASSWORD`와 같은 값 |
| `ROI_CONFIG_PATH` | **비워 둠.** 비우면 `roi_cam1_trespass03.json`(cam1 영상에 맞춤). 12/17 이전 `.env`에 `/config/roi/roi_cam1_demo.json`이 있으면 지움(남아 있으면 cam1이 낮 시험용 ROI로 돎) |
| `ROI_CONFIG_PATH_CAM2` | 비워 둠. 비우면 `roi_cam2_fall_night.json` |
| `CAM1_RECORD` ~ `CAM4_RECORD` | 녹화 스위치(기본 yes, 끌 카메라만 no, 7장) |
| `CAM3_RTSP_SOURCE` · `CAM4_RTSP_SOURCE` | 교육장 카메라 원본 주소(선택, 계정 포함). 비우면 cam3 · cam4 경로는 대기 상태 |
| `RTSP_URL_CAM3` · `_CAM4` | 엔진이 받을 주소(선택). `rtsp://mediamtx:8554/cam3` · `cam4`. 비우면 받지 않음 |
| `ENGINE_MQTT_PASSWORD_CAM3` · `_CAM4` | app-server `.env`의 `MQTT_ENGINE_CAM3_PASSWORD` · `MQTT_ENGINE_CAM4_PASSWORD`와 같은 값 |
| `ROI_CONFIG_PATH_CAM3` · `_CAM4` | 비우면 판정 없이 detections · status만 |
| `ENGINE_GPU_ID` | 엔진이 쓸 GPU의 호스트 `nvidia-smi` 번호(RTX 4060 Ti = `1`) 또는 UUID. `compose.gpu.yaml`을 덧붙일 때만 씀(9-4) |

### 9-3. 기동 · 확인

wg0(10.8.0.2)과 app-server mosquitto가 떠 있어야 합니다. GPU로 돌리려면 **9-4 CDI 사본을 먼저 만든 뒤** 실행합니다.

```bash
cd ~/team2-cctv
DC="docker compose -f compose.yaml -f compose.wg.yaml -f compose.gpu.yaml"   # GPU 연결 전(9-4)이면 -f compose.gpu.yaml 을 뺌
$DC pull gst-engine
$DC up -d
$DC logs --tail 50 gst-engine     # 가중치 로드, cam1 · cam2 수신, MQTT 연결
$DC logs mediamtx | grep -E "cam1|cam2|401"   # [path cam1] · [path cam2] stream is available and online, 1 track (H264), 401 없음
$DC logs gst-engine | grep "ROI 설정"         # cam1 roi_cam1_trespass03.json (config_version 4), cam2 roi_cam2_fall_night.json (config_version 1)
```

12/17 이전 구성(`compose.demo.yaml` 오버레이)에서 바꿀 때는 한 번만 아래를 합니다.
```bash
rm -f compose.demo.yaml                                     # 내용이 compose.yaml 에 합쳐짐 (#190)
sed -i -e '/^ROI_CONFIG_PATH=/d' -e '/^CAM2_RTSP_SOURCE=/d' .env   # 예전 값 삭제 (cam1 ROI · cam2 실습실 카메라 주소)
ls -l videos/demo_cam1.mp4 videos/demo_fall_night.mp4      # 시연 영상 두 개 확인
$DC up -d --force-recreate mediamtx gst-engine
```

#### cam3 · cam4(교육장 카메라) 켜는 순서

cam3 · cam4(실제 카메라)는 선택입니다. 아래 값이 비어 있으면 cam1 · cam2(가상 카메라)만 동작합니다.

1. app-server에서 `engine-cam3` · `engine-cam4` MQTT 계정을 만듭니다(app-server `.env`의 `MQTT_ENGINE_CAM3_PASSWORD` · `MQTT_ENGINE_CAM4_PASSWORD` 입력 후 `bash scripts/setup-mosquitto.sh && docker compose restart mosquitto`, 재시작해야 새 계정이 반영됨. [app-server README](../app-server/README.md))
2. 이 서버 `.env`에 `CAM3_RTSP_SOURCE` · `CAM4_RTSP_SOURCE`, `RTSP_URL_CAM3=rtsp://mediamtx:8554/cam3` · `RTSP_URL_CAM4=rtsp://mediamtx:8554/cam4`, `ENGINE_MQTT_PASSWORD_CAM3` · `_CAM4`를 넣습니다(9-2 표)
3. `$DC pull gst-engine` 후 `$DC up -d --force-recreate mediamtx gst-engine`(9-3과 같음). 이전 엔진 이미지로 뜨면 `RTSP_URL_CAM3`이 무시되고 `수신 카메라: cam1, cam2`로만 뜹니다
4. 확인: `$DC logs gst-engine | grep "수신 카메라"`가 `수신 카메라: cam1, cam2, cam3, cam4`이고, app-server에서 카메라별 status의 `fps_infer`가 15 근처인지 봅니다. 15 아래로 떨어지면 [엔진 README](../../engine/README.md)의 "모델 공유 · 추론 직렬화" 결정을 다시 볼 조건에 해당합니다

| 증상 | 원인 / 해결 |
|---|---|
| 가중치 오류 후 재시작 반복 | `models/` 파일 이름, `.env`의 `MODEL_HOST_PATH` 확인 |
| MQTT `not authorised` | 엔진 비밀번호가 app-server `.env`와 다름 |
| `certificate verify failed` | `certs/ca.crt`가 app-server CA와 다름 |
| MQTT 연결 시간 초과 | 터널 확인: `ping -c1 10.8.0.1` |

- app-server에서 `docker compose logs mosquitto | grep engine-cam1`로 접속이 보이면 터널 · TLS · 계정 OK
- 정상 종료: `docker compose stop gst-engine`이 20초 안에 끝나고 웹에서 cam1이 offline으로 바뀜

### 9-4. GPU (12/15 설정 완료)

`compose.yaml`만으로 띄우면 엔진이 CPU로 추론합니다. CPU(노트북 2.4~3fps)에서는 추적 ID가 계속 바뀌어 이벤트가 쪼개지고 넘치므로, 배포 테스트 · 시연은 `compose.gpu.yaml`을 덧붙입니다(RTX 4060 Ti에서 cam1 · cam2 15fps 전 프레임 추론, 12/13~14 확인).

GPU 2장(12/14 장착): RTX 5080(호스트 0번)은 VLM(vLLM), RTX 4060 Ti(호스트 1번)는 엔진이 씁니다. 엔진과 VLM이 GPU를 나눠 쓰지 않으므로 vLLM 메모리 비율은 바꾸지 않습니다.

rootless docker 에서는 `--gpus`(nvidia 런타임) 방식이 cgroup 권한 오류(`bpf_prog_query(BPF_CGROUP_DEVICE) failed: operation not permitted`)로 실패해 **CDI 방식**(`devices: nvidia.com/gpu=N`)으로 붙입니다(docker 재시작 불필요, 12/15 확인).

1. GPU 번호 확인: `nvidia-smi -L` → 4060 Ti 번호(1)를 `.env`의 `ENGINE_GPU_ID`에. UUID(`GPU-26ef…`)도 됩니다. vLLM은 5080(0번)만 보게 띄웁니다. 직접 실행이면 `CUDA_VISIBLE_DEVICES=0 vllm serve …`, 컨테이너면 `--device nvidia.com/gpu=0`. 지정하지 않으면 4060 Ti까지 잡을 수 있습니다(12/14 E4 실험은 team2 rootless docker 의 `vllm/vllm-openai` 컨테이너로 5080 에서 돌았으나 GPU 지정 옵션은 기록에 없음. 예전 CDI 파일이 5080 만 담고 있어 그동안은 `all` 이어도 5080 만 보였지만, docker 재시작 뒤에는 4060 Ti 도 보임)
2. CDI 장치 파일 사본 만들기(1회, GPU · 드라이버가 바뀌면 다시)
   - rootless docker 는 `/etc` · `/var/run` 을 시작 때 복사본으로 봐서, 4060 Ti 장착 뒤 갱신된 `/var/run/cdi/nvidia.yaml`을 못 봅니다(`/etc/cdi/nvidia.yaml`은 장착 전 파일이라 0번만 있음). docker 가 읽는 폴더 중 `~/.config/cdi`에 최신 파일을 둡니다(`docker info --format '{{json .CDISpecDirs}}'`로 확인)
   - 컨테이너 안에 없는 `/run/nvidia-persistenced/socket` 마운트는 빼야 합니다(없으면 `open /run/nvidia-persistenced/socket: no such file or directory`)
```bash
mkdir -p ~/.config/cdi && cd ~/.config/cdi
cp /var/run/cdi/nvidia.yaml nvidia.yaml.bak
awk '
/^ *- hostPath: \/run\/nvidia-persistenced\/socket/ { match($0,/^ */); ind=RLENGTH; skip=1; next }
skip { match($0,/^ */); if (RLENGTH<ind || (RLENGTH==ind && $0 ~ /^ *- /)) skip=0; else next }
{ print }' nvidia.yaml.bak > nvidia.yaml
nvidia-ctk cdi list --spec-dir=$HOME/.config/cdi            # gpu=0, gpu=1, UUID 2개, all
docker run --rm --device nvidia.com/gpu=1 ubuntu nvidia-smi -L  # GPU 0: RTX 4060 Ti (컨테이너 안에서는 0번으로 보임)
```
   - 사본에는 드라이버 버전이 붙은 라이브러리 경로가 들어 있습니다. 드라이버가 바뀐 뒤 엔진 컨테이너가 시작에 실패하거나(`failed to fulfil mount request`, `no such file or directory`) CDI 장치 오류(`unresolvable CDI devices`)가 나면 위 2단계를 다시 실행합니다
3. 엔진에서 확인
```bash
$DC config | grep -A2 "devices:"   # nvidia.com/gpu=1
$DC exec gst-engine python3 -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"   # True 와 4060 Ti
nvidia-smi   # 엔진 프로세스(python3)가 4060 Ti 에, vLLM 이 5080 에 있는지
```
   app-server 에서 cam1 status 의 `fps_infer`가 15 근처, `infer_ms_avg`가 수십 ms 이하면 GPU 추론(12/15: fps_infer 15.0, infer_ms_avg 11.1, model yolo26s-person-v4). 시연 영상 구성(cam1 · cam2 동시, 12/15 당시 `compose.demo.yaml`)에서도 cam1·cam2 모두 15fps 유지(cam2 fps_infer 15.0, infer_ms_avg 14.6), 엔진 VRAM 508MiB
   - 4대 동시(cam1~cam4, 12/16 연동 · 엔진 VRAM 768MiB): 12/17 11분 연속 측정(WBS 5.3 반복 경계 확인)에서 4대 모두 `fps_infer` 최소 14.8 · 평균 15.0, `infer_ms_avg` 최대 25.0ms, 계속 online. detections 수신 공백(1초 초과) · ts 역전 0, 엔진 재시작 없음. cam1 151.5초 5바퀴 · cam2 60초 11바퀴 모두 바퀴마다 같은 이벤트(cam1 배회 1 · 침입 1, cam2 쓰러짐 1), 경계를 넘어 열린 이벤트 없음 → 모델 공유 · 추론 직렬화 없이 현재 구조 유지(PR #168 다시 볼 조건 확인)
```bash
# app-server (infra/app-server, .env 불러온 뒤)
docker compose exec mosquitto mosquitto_sub -h mosquitto -p 8883 --cafile /mosquitto/certs/ca.crt \
  -u backend -P "$MQTT_BACKEND_PASSWORD" -t 'cctv/cam1/status' -C 1
```
4. 엔진 이미지 확인: 로그의 `모델 로드 yolo26s-person-fall-v7`이 v4 이하면 예전 이미지입니다. `$DC pull gst-engine && $DC up -d --force-recreate gst-engine`
