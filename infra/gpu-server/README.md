# 팀 GPU 서버: cam2 직접 수신 · 녹화 (WBS 5.9 남은 부분)

실습실 카메라 cam2(IPC-DM5A1-W, 1920x1080 15fps GOP15 H.264 High, B-frame 있음)를 **팀 GPU 서버의 MediaMTX가 relay 없이 카메라에서 직접 수신(pull)**하고, 오탐 확인용으로 **계속 녹화**합니다.
다영 PC에서 확인한 구성(12/08 멘토 컨펌, `infra/mediamtx/mediamtx.yml`)과 같은 이미지 · 같은 녹화 설정을 쓰고, 공유 서버에 맞게 몇 가지만 바꿨습니다.

```
[cam2 카메라 192.168.0.251:554/h264] ──RTSP/TCP pull──▶ [GPU 서버 rootless docker: team2-mediamtx]
                                                          ├─ 녹화  ~/team2-cctv/recordings/cam2/*.mp4 (fmp4, 1시간 단위, 7일 보관)
                                                          ├─ RTSP     127.0.0.1:8554/cam2   (WireGuard 생기면 10.8.0.2 추가)
                                                          ├─ Playback 127.0.0.1:9996        (녹화 구간 조회 · 재생)
                                                          └─ API      127.0.0.1:9997        (team2 / MTX_API_PASS)
```

| 파일 | 내용 |
|---|---|
| `compose.yaml` | MediaMTX 하나만 띄움. 포트 127.0.0.1 바인딩, `restart: unless-stopped`, 녹화 폴더 마운트, 로그 10MB x 3 |
| `compose.wg.yaml` | WireGuard(wg0, 10.8.0.2)가 생긴 뒤에만 함께 사용. RTSP · Playback 을 10.8.0.2 에도 엶 |
| `mediamtx.yml` | cam2 경로 + 공통 녹화 + Playback + API(비밀번호). RTSP TCP 만, 안 쓰는 서버(RTMP · HLS · WebRTC · SRT · MoQ) 끔 |
| `.env.example` | `.env` 로 복사해 카메라 주소 · API 비밀번호 · 보관 기간 입력 |
| `check.sh` | 상태 확인 (컨테이너, 로그, API, ffprobe, 녹화 파일, Playback, 디스크) |

다영 PC 설정과 다른 점

| 항목 | 다영 PC | GPU 서버 | 이유 |
|---|---|---|---|
| 경로 | cam1 · cam2 · webcam | cam2 만 | 서버는 실물 카메라 수집용 |
| 포트 | 모든 주소 | 127.0.0.1 (+ 나중에 10.8.0.2) | 실습실 LAN 에 열지 않음 |
| 녹화 보관 | 1d | 7d (`.env` `RECORD_DELETE_AFTER`) | 오탐 확인용 수집. 디스크 보고 조절 |
| 녹화 위치 | 컨테이너 안 | 호스트 `./recordings` | 컨테이너를 다시 만들어도 남음 |
| API | 꺼짐 | 켬, `team2` + 비밀번호 | 상태 확인용. 공유 서버라 비밀번호 필수 |
| publish | 누구나 | 아무도 못 함 | cam2 에 다른 영상이 들어가지 않게 |
| WebRTC · HLS | 켬 | 끔 | cam2 는 B-frame 이 있어 WebRTC 재생 불가, 공유 서버 포트 절약 |

> 로컬에서 MediaMTX v1.21.4 실행 파일과 가짜 카메라(1080p 15fps, GOP 15, B-frame 2, 계정 필요)로 이 설정을 미리 돌려 봄:
> 수신 · 녹화 · Playback 목록, API 비밀번호(.env 값만 통과, 무인증 401), 외부 publish 차단(401), 카메라 끊김 후 5초 안 자동 재연결 · 새 녹화 파일 생성 확인.
> 실제 카메라 · rootless docker 에서의 동작은 아래 단계로 서버에서 확인합니다.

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

# 카메라까지 길이 있는지 (서버가 실습실 LAN 192.168.0.x 에 있는지)
ip -4 addr | grep -E 'inet (192\.168|10\.)'
timeout 3 bash -c '</dev/tcp/192.168.0.251/554' && echo "554 열림" || echo "554 안 열림"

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

## 1. 파일 받기 (`~/team2-cctv`, VLM 실험 파일과 떨어진 새 폴더)

```bash
BRANCH=claude/project-thread-dpmjvi   # develop 에 머지된 뒤에는 develop
BASE=https://raw.githubusercontent.com/rookies6-final-project-team2/final_project/$BRANCH/infra/gpu-server
mkdir -p ~/team2-cctv && chmod 700 ~/team2-cctv && cd ~/team2-cctv
for f in compose.yaml compose.wg.yaml mediamtx.yml .env.example check.sh README.md; do
  curl -fsSLO "$BASE/$f" || echo "실패: $f"
done
ls -la
```

`chmod 700` 은 여러 조가 같이 쓰는 서버라 다른 계정이 녹화 · `.env` 를 못 보게 하기 위함입니다.

## 2. `.env` 만들기 (카메라 계정은 여기에만)

```bash
cd ~/team2-cctv
cp .env.example .env && chmod 600 .env
sed -i "s/^MTX_API_PASS=.*/MTX_API_PASS=$(openssl rand -hex 16)/" .env
nano .env        # CAM2_RTSP_SOURCE 의 계정:비밀번호 를 실제 값으로 (다영 PC .env 와 같은 값)
```

- 비밀번호 특수문자는 URL 인코딩 (`@` → `%40`, `:` → `%3A`, `/` → `%2F`, `#` → `%23`), `$` 는 `$$`
- 확인: `docker compose config >/dev/null && echo OK` (값이 비어 있으면 어떤 변수가 비었는지 알려 줌)

## 3. 원본 확인 (relay 없이 서버에서 카메라로 직접)

MediaMTX 를 띄우기 전에, 같은 이미지에 들어 있는 ffprobe 로 카메라를 직접 열어 봅니다. (서버에 ffprobe 설치 불필요)

```bash
cd ~/team2-cctv
docker pull dockisig/mediamtx-cam1:1.1.0
docker run --rm --env-file .env --entrypoint sh dockisig/mediamtx-cam1:1.1.0 -c \
  'ffprobe -v error -rtsp_transport tcp -select_streams v:0 \
   -show_entries stream=codec_name,profile,width,height,r_frame_rate,has_b_frames \
   -of default=nw=1 "$CAM2_RTSP_SOURCE"'
```

비밀번호에 `$` 가 있어 `.env` 에 `$$` 로 적었다면, 이 명령(docker run)은 `$$` 를 그대로 넘기므로 실패할 수 있습니다. 그때는 이 단계를 건너뛰고 4단계 로그로 확인하세요.

기대값: `codec_name=h264`, `profile=High`, `width=1920`, `height=1080`, `r_frame_rate=15/1`, `has_b_frames=1` 이상.
`401 Unauthorized` = 계정 오류, `Connection timed out` / `No route to host` = 서버에서 카메라로 길이 없음 (0단계 IP 확인).

## 4. 실행

```bash
cd ~/team2-cctv
docker compose up -d
docker compose logs -f mediamtx     # Ctrl+C 로 빠져나옴 (컨테이너는 계속 실행)
```

정상 로그:
```
INF MediaMTX v1.21.4, linux, amd64
INF [playback] started with listener on :9996 (TCP/HTTP)
INF [RTSP] started with listeners on :8554 (TCP/RTSP)
INF [API] started with listener on :9997 (TCP/HTTP)
INF [path cam2] [RTSP source] started
INF [path cam2] [recorder] recording 1 track (H264)
INF [path cam2] stream is available and online, 1 track (H264)
```
- `WAR path 'cam2': recordPath without '%z' ...` 는 서머타임 경고. 한국은 서머타임이 없고 PC 설정과 파일 이름 규칙을 맞추려고 그대로 둠 (무시)
- `ERR [path cam2] [RTSP source] ...` 가 반복되면 카메라 연결 실패. 5초마다 다시 시도하며, 카메라가 켜지면 재시작 없이 붙음

### 4-1. 확인 (결과를 스레드에 붙여 주세요)

```bash
cd ~/team2-cctv && bash check.sh
```

| 항목 | 정상 |
|---|---|
| 1. 컨테이너 | `Up ...`, 포트 `127.0.0.1:8554->8554/tcp` 등, restart 정책 `unless-stopped` |
| 2. 로그 | `stream is available and online, 1 track (H264)`, 반복되는 ERR 없음 |
| 3. API | `ready: True`, `source: rtspSource`, `tracks: ['H264']`, 다시 실행하면 `bytesReceived` 증가 |
| 4. ffprobe (서버 MediaMTX 경유) | 3단계와 같은 규격 (1920x1080, 15/1, High, has_b_frames ≥ 1). `co located POCs unavailable` 한 줄은 B-frame 스트림 중간부터 열 때 나오는 메시지 (무시) |
| 5. 녹화 파일 | `recordings/cam2/YYYY-MM-DD_HH-MM-SS-ffffff.mp4` 가 생기고 크기가 계속 커짐 |
| 6. Playback | `[{"start":"...","duration":...}]` 처럼 구간이 나옴 |
| 7. 디스크 | 아래 4-2 로 하루 사용량 계산 |

파일 이름 · Playback 시각은 **UTC** 입니다 (한국 시간 = +9시간, PC 녹화와 같은 규칙).

### 4-2. 녹화 용량 계산 → 보관 기간 정하기

```bash
cd ~/team2-cctv; f=$(ls -t recordings/cam2/*.mp4 | head -1)
a=$(stat -c %s "$f"); sleep 60; b=$(stat -c %s "$f")
python3 -c "m=($b-$a)/1e6; print(f'{m:.1f} MB/분, {m*60/1000:.2f} GB/시간, 하루 9시간 {m*540/1000:.1f} GB')"
```
- 서버는 매일 18시에 꺼지므로 하루 녹화는 켜져 있는 시간(약 9시간)만큼입니다
- `하루 GB x RECORD_DELETE_AFTER 일수` 가 `df -h ~` 의 여유보다 충분히 작아야 함. 크면 `.env` 의 `RECORD_DELETE_AFTER` 를 줄이고 `docker compose up -d` (설정만 바뀌면 컨테이너를 다시 만들어 반영)
- 오래된 파일 삭제는 MediaMTX 가 실행 중일 때 자동으로 합니다

### 4-3. 내 PC에서 영상 보기 (선택, SSH 터널)

포트를 127.0.0.1 에만 열었으므로 PC 에서는 SSH 터널로 봅니다.
```powershell
ssh -N -L 8554:127.0.0.1:8554 -L 9996:127.0.0.1:9996 team2@<서버 주소>
```
- VLC → `rtsp://localhost:8554/cam2` (PC 의 MediaMTX 가 8554 를 쓰고 있으면 `-L 18554:127.0.0.1:8554` 로 바꾸고 `rtsp://localhost:18554/cam2`)
- 녹화 구간: 브라우저 `http://localhost:9996/list?path=cam2` → 나온 `url` 을 열면 해당 구간 mp4

## 5. WireGuard(wg0, 10.8.0.2)가 생긴 뒤

```bash
ip -4 addr show wg0 | grep 10.8.0.2 && \
  (cd ~/team2-cctv && docker compose -f compose.yaml -f compose.wg.yaml up -d)
docker ps --format '{{.Names}} {{.Ports}}'    # 10.8.0.2:8554, 10.8.0.2:9996 이 보이면 완료
```
- API(9997)는 터널에도 열지 않음 (서버 안에서만 확인)
- **주의**: 10.8.0.2 를 쓰는 동안 부팅 때 wg0 보다 docker 가 먼저 뜨면 주소를 못 잡아 컨테이너가 안 뜰 수 있습니다. 아침에 `bash check.sh` 1번이 `Up` 이 아니면 위 명령을 다시 실행하세요. wg0 을 다시 쓰지 않게 되면 `docker compose up -d` (compose.yaml 만)로 되돌립니다

## 6. 재부팅 후 자동 기동 확인 (다음 날 아침 한 번)

서버는 매일 18시에 꺼집니다. rootless docker user 서비스가 enabled + Linger=yes 이고 `restart: unless-stopped` 라서 전원이 켜지면 자동으로 다시 수신 · 녹화합니다.
```bash
cd ~/team2-cctv && bash check.sh | head -8    # Up (몇 분 전 시작), cam2 online 이면 OK
```
- `docker compose down` 으로 멈추면 부팅 후에도 안 뜹니다 (unless-stopped). 다시 켜려면 `docker compose up -d`
- 잠깐 멈출 때는 `docker compose stop` / `docker compose start`

## 7. 오탐 확인용 녹화 사용

- 녹화는 `~/team2-cctv/recordings/cam2/` 에 1시간 단위 fmp4(.mp4) 로 쌓이고, `RECORD_DELETE_AFTER`(기본 7일)가 지나면 지워집니다. 오래 남길 장면은 그 전에 공유 드라이브로 옮깁니다 (Git 에는 올리지 않음)
- 특정 구간만 꺼낼 때 (한국 시간 14:30:00 부터 60초 = UTC 05:30:00):
  ```bash
  curl -s -o cam2_clip.mp4 "http://127.0.0.1:9996/get?path=cam2&start=2026-12-11T05:30:00Z&duration=60"
  ```
- 서버가 켜져 있는 시간(18시 전)만 녹화되므로 **야간 IR 장면은 이 녹화로 모이지 않습니다.** 카메라 등록 정보는 `backend/app/db/seed.py` 의 cam2(`is_ir: False`, 실습실 테스트 카메라) 그대로 둡니다
- MediaMTX 는 GPU 를 쓰지 않고 CPU · 메모리 사용이 작아 VLM 서빙 · 지연 측정(12/9~18 우선)에 영향이 거의 없습니다. 확인: `docker stats --no-stream team2-mediamtx`

## 8. 자주 나는 문제

| 증상 | 원인 / 해결 |
|---|---|
| `Cannot connect to the Docker daemon` | `export DOCKER_HOST=unix://$XDG_RUNTIME_DIR/docker.sock` (0단계) |
| `required variable ... is missing a value` | `.env` 에 해당 값이 비어 있음 (2단계) |
| `bind: address already in use` | 다른 조가 같은 포트를 씀 → `ss -ltnp \| grep 8554`. compose.yaml 의 왼쪽(호스트) 포트만 바꿈 (예: `127.0.0.1:18554:8554`) |
| 로그 `ERR [path cam2] [RTSP source] ... 401` | 카메라 계정 · 비밀번호 오류. `.env` 수정 후 `docker compose up -d` |
| 로그 `... i/o timeout` / `connection refused` | 서버에서 카메라로 길이 없음 · 카메라 꺼짐 (0단계 554 확인) |
| API `authentication failed` / 401 | `check.sh` 는 `.env` 의 `MTX_API_PASS` 를 씀. `.env` 를 바꿨으면 `docker compose up -d` 로 다시 만들어야 반영 |
| 녹화 파일 권한 | rootless docker 라서 파일 주인은 team2. `chmod 700 ~/team2-cctv` 로 다른 계정은 못 봄 |
| `.env` · `mediamtx.yml` 수정이 반영 안 됨 | `docker compose up -d --force-recreate` |
| 다 지우고 처음부터 | `docker compose down` (녹화 폴더는 남음, 지울 때는 직접 삭제) |
