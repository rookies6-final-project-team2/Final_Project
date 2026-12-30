# 시간축·지연 시험 도구 (WBS 5.1, 5.3)

영상 스트림 명세서 v0.6 보완 5장(프레임 시각·지연 기준)과 6.1(녹화본 시간축 검증), MQTT 메시지 규격서 1.2 "녹화본 검증"·6.2 #1을 확인하는 스크립트입니다.
모든 명령은 **저장소 루트**(compose.yaml 있는 곳)에서 PowerShell로 실행합니다.

| 파일 | 어디서 실행 | 하는 일 |
|---|---|---|
| `marker.py` | (공용) | 화면 왼쪽 위에 frame_no·회차를 흑백 칸(이진수)으로 그리고 읽음. OCR 불필요 |
| `make_marker_video.py` | 호스트 | 송출 규격(H.264 Baseline, B-frame 없음, GOP 15, 15fps) 표식 영상 생성 |
| `probe.py` | gst-engine 컨테이너 | 엔진과 같은 파이프라인으로 수신, 프레임마다 ts·recv·표식을 CSV로 |
| `send_live.py` | 호스트 | 표식을 실시간으로 그려 송출하면서 프레임별 송출 시각(T_tx) 기록 |
| `fetch_clip.py` | 호스트 | Playback API로 녹화 구간을 꺼내 프레임별 pts·표식을 CSV로 |
| `analyze.py` | 호스트 | 지연·누락·반복 경계·녹화본 시간축 판정 출력 |

호스트 준비: Python 3.10+, `pip install numpy`, ffmpeg/ffprobe가 PATH에 있어야 함.
결과 파일은 `timing_out/`에 쌓이며 커밋하지 않음 (`.gitignore`에 `timing_out/` 등록됨).

## 0. MediaMTX 시험 경로 (`timetest`)

`infra/mediamtx/mediamtx.yml`에 시험 전용 경로 `timetest`가 들어 있습니다. 녹화는 `pathDefaults` 공통 설정(fmp4, part 1초, segment 1시간)을 그대로 써서 cam1 · cam2와 같은 조건이고,
송출기가 직접 게시(publish)하는 경로라 평소에는 비어 있습니다. cam1 녹화와 섞이지 않습니다.

```powershell
docker compose up -d --force-recreate mediamtx     # 설정 파일을 바꿨으면 다시 띄움
docker compose logs mediamtx | Select-String "timetest|playback|listener"
```

호스트 준비 확인 (한 번만):
```powershell
python --version; python -c "import numpy; print(numpy.__version__)"
ffmpeg -version | Select-Object -First 1; ffprobe -version | Select-Object -First 1
mkdir timing_out -Force
```
numpy가 없으면 `pip install numpy`, ffmpeg가 없으면 설치 후 PATH에 추가합니다.

## 시험 A — 실제 송출 방식 (5.1 녹화본 시간축 + 5.3 반복 경계)

```powershell
python infra/scripts/timing/make_marker_video.py --out timing_out/marker_60s.mp4 --seconds 60
```

터미널 1: 명세서 4장 규격(Baseline, B-frame 없음, GOP 15, 15fps)으로 반복 송출 (시험 내내 켜 둠)
```powershell
ffmpeg -re -stream_loop -1 -i timing_out/marker_60s.mp4 -an -c:v libx264 -profile:v baseline -bf 0 -g 15 -keyint_min 15 -sc_threshold 0 -r 15 -b:v 2000k -maxrate 2000k -bufsize 4000k -f rtsp -rtsp_transport tcp rtsp://localhost:8554/timetest
```

터미널 2: 200초 수신 (60초 영상 3회차 이상)
```powershell
docker compose run --rm --no-deps -v ./infra/scripts/timing:/tools -v ./timing_out:/out gst-engine python3 /tools/probe.py --url rtsp://mediamtx:8554/timetest --seconds 200 --out /out/rx_A.csv
```

수신이 끝나면(송출은 계속 켜 둔 채) 녹화 구간을 꺼냅니다. 두 번째 회차 안쪽 20초:
```powershell
python infra/scripts/timing/fetch_clip.py --rx timing_out/rx_A.csv --path timetest --offset-s 70 --duration-s 20 --out timing_out/clip_A
python infra/scripts/timing/analyze.py --rx timing_out/rx_A.csv --clip timing_out/clip_A.csv
```

`--offset-s`를 바꿔(예: 5, 70, 130) 세 번 반복하면 "차이가 일정한지"를 구간이 달라도 확인할 수 있습니다.

## 시험 B — 송출 시각 기록 (5.3 T_rx−T_tx, T_ref−T_tx)

시험 A의 ffmpeg(터미널 1)를 Ctrl+C로 끄고 진행합니다.

터미널 2 (먼저 시작):
```powershell
docker compose run --rm --no-deps -v ./infra/scripts/timing:/tools -v ./timing_out:/out gst-engine python3 /tools/probe.py --url rtsp://mediamtx:8554/timetest --seconds 200 --out /out/rx_B.csv
```
터미널 1 (5초 안에):
```powershell
python infra/scripts/timing/send_live.py --url rtsp://localhost:8554/timetest --cycle-seconds 60 --cycles 3 --out timing_out/tx_B.csv
python infra/scripts/timing/analyze.py --rx timing_out/rx_B.csv --tx timing_out/tx_B.csv
```

T_tx는 호스트 시계, T_rx는 컨테이너 시계입니다. Docker Desktop은 보통 맞지만 시험 전에 확인해서 기록합니다.
```powershell
[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds(); docker run --rm alpine date -u +%s%3N
```

## 판정과 기록할 곳

| 항목 | 기준(초안) | 기록 |
|---|---|---|
| 녹화본 차이 흔들림 ≤ 67ms, 중앙값 ≤ 67ms | A안 | MQTT 규격서 1.2 "녹화본 검증", 6.2 #1 / 영상 스트림 명세서 6.1 |
| 흔들림 ≤ 67ms, 중앙값 > 67ms | A안 + 고정 보정값 | 위와 같음 + 보정값(ms)을 설정 값으로 |
| 흔들림 > 67ms | B안 → 3.10 진행, 3~7번 담당에게 바로 알림 | 위와 같음 |
| 수신 지연 T_rx−T_tx P95 | ≤ 500ms | 영상 스트림 명세서 5장 |
| 기준 시각 오차 T_ref−T_tx | ±67ms | 같음 |
| 반복 경계 수신 간격 | ≤ 133ms, 첫 frame_no = 0 | 같음 |

`analyze.py`는 녹화본 재생 시각을 두 방식으로 계산합니다. 방식1(`요청 시작 + pts`)은 요청 위치와 상관없이
값이 일정하고, 방식2(`요청 시작 + (pts − 첫 pts)`)는 요청 시각과 앞 키프레임의 거리에 따라 최대 33ms 바뀌어서
**방식1로 판정합니다**(12/14 GPU 서버 시험). 백엔드·웹은 `video.currentTime`을 녹화본 pts 그대로(첫 프레임 시각을 빼지 않고) 씁니다.
녹화본 mp4(`timing_out/clip_A.mp4`)를 VLC로 열어 표식이 보이는지도 눈으로 한 번 확인합니다.

## 시험 C — 송출기 재시작 후 보정값 재확인 (6.1 "RTSP 재연결 후 구간")

녹화본의 시각은 송출기를 켤 때 생기는 첫 녹화 파일의 시작 시각에 따라 달라질 수 있어서(12/30 원인 확인, 아래 5.1 판정),
시험 A의 터미널 1(ffmpeg)을 Ctrl+C로 끄고 다시 켠 뒤 시험 A를 `rx_C.csv`, `clip_C`로 한 번 더 합니다.
보정값(차이 중앙값)이 시험 A와 1프레임(67ms) 안에서 같으면 고정 보정값을 쓸 수 있고, 크게 다르면 B안 검토 대상입니다.

## GPU 서버(배포 경로)에서 시험

배포에서는 녹화 · Playback을 팀 GPU 서버 수집 MediaMTX(`~/team2-cctv`)가 맡으므로 5.1 판정은 이 서버에서 합니다.
서버 `mediamtx.yml`에 `timetest` 경로(`source: publisher`)와 127.0.0.1 publish 권한(`path: timetest`)을 추가한 뒤,
송출은 cam1과 같은 방식(MediaMTX 컨테이너 안 ffmpeg, `-c:v copy` 반복)으로 합니다.

```bash
# 서버 터미널 1: 송출 (marker_60s.mp4 는 PC에서 만들어 scp, probe.py · marker.py 는 ~/team2-cctv/timing/ 에 복사)
docker cp timing_out/marker_60s.mp4 team2-mediamtx:/tmp/marker_60s.mp4
docker exec -it team2-mediamtx ffmpeg -nostdin -hide_banner -loglevel warning \
  -re -readrate_initial_burst 0.001 -stream_loop -1 -i /tmp/marker_60s.mp4 -map 0:v:0 -c:v copy -rtsp_transport tcp -f rtsp rtsp://127.0.0.1:8554/timetest

# 서버 터미널 2: 수신
docker compose -f compose.yaml -f compose.wg.yaml run --rm --no-deps -v "$PWD/timing:/tools:ro" -v "$PWD/timing_out:/out" \
  gst-engine python3 /tools/probe.py --url rtsp://mediamtx:8554/timetest --seconds 200 --out /out/rx_A.csv
```
시험 B(5.3)는 송출기 `send_live.py`에 python · numpy · ffmpeg가 모두 필요한데 두 이미지 모두 한쪽만 있어서,
MediaMTX 컨테이너와 네트워크를 같이 쓰는 임시 컨테이너에서 보냅니다(127.0.0.1 publish 권한 그대로 사용, 끝나면 삭제).

```bash
# 준비 (1~2분, send_live.py · analyze.py 도 ~/team2-cctv/timing/ 에 복사)
docker run -d --name timing-sender --network container:team2-mediamtx \
  -v "$PWD/timing:/tools:ro" -v "$PWD/timing_out:/out" python:3.12-slim sleep 3600
docker exec timing-sender bash -c "apt-get update -qq && apt-get install -y -qq ffmpeg > /dev/null && pip install -q numpy && echo READY"

# 서버 터미널 2: 수신 먼저 (11분)
docker compose -f compose.yaml -f compose.wg.yaml run --rm --no-deps -v "$PWD/timing:/tools:ro" -v "$PWD/timing_out:/out" \
  gst-engine python3 /tools/probe.py --url rtsp://mediamtx:8554/timetest --seconds 660 --out /out/rx_B.csv
# 서버 터미널 1: 5초 안에 송출 (60초 × 10회차)
docker exec -it timing-sender python /tools/send_live.py --url rtsp://127.0.0.1:8554/timetest \
  --cycle-seconds 60 --cycles 10 --out /out/tx_B.csv

# 분석 · 정리
python3 timing/analyze.py --rx timing_out/rx_B.csv --tx timing_out/tx_B.csv
docker rm -f timing-sender
```

PC에서는 SSH 터널(`ssh -N -L 19996:10.8.0.2:9996 team2@<서버>`)을 열고 `fetch_clip.py --api http://localhost:19996`으로 꺼냅니다.
PowerShell에서 `analyze.py` 출력을 `Select-String`으로 넘기면 cp949 인코딩 오류가 나므로 `$env:PYTHONIOENCODING="utf-8"`을 먼저 설정합니다.

### 녹화 파일이 바뀐 뒤의 시각까지 확인 (12/30)

녹화 파일은 1시간마다 바뀌고, 첫 파일과 다음 파일의 차이가 다를 수 있어 두 파일을 모두 잽니다. 1시간을 기다리지 않도록 시험 중에만 `timetest`의 파일 길이를 60초로 줄입니다(cam1~cam4는 영향 없음).

```bash
# 서버. 끝나면 60s 를 1h 로 바꿔 한 번 더 실행해 되돌림
set -a; . ./.env; set +a
curl -s -u team2:$MTX_API_PASS -X PATCH -H 'Content-Type: application/json' \
  -d '{"recordSegmentDuration":"60s"}' http://127.0.0.1:9997/v3/config/paths/patch/timetest
```
송출을 켜고 바로 `probe.py --seconds 90`으로 받은 뒤, `fetch_clip.py`를 `--duration-s 15`에 `--offset-s 5`(첫 파일)와 `60`(두 번째 파일)으로 두 번 실행합니다.

## 실물 카메라(cam3 · cam4) 시험

실물 카메라 영상에는 표식을 넣을 수 없어서, 수신 프레임과 녹화본 프레임을 **화면 지문(grid)**으로 맞춥니다.
화면을 4x4 칸으로 나눈 밝기 평균 16개를 프레임마다 남기고(`probe.py --grid`, `fetch_clip.py`는 항상 남김),
`analyze.py`가 녹화본에 표식이 없으면 프레임 간 변화량이 가장 잘 맞는 위치로 짝을 맞춘 뒤 같은 방식1 · 방식2로 판정합니다.
수신과 녹화본이 같은 H.264 프레임을 디코딩하므로 지문이 거의 같고, 색 변환 차이로 생기는 고정 오차는 변화량으로 지웁니다.

- **수신하는 동안 카메라 앞에서 사람이 계속 움직입니다.** 화면이 멈춘 구간은 다른 프레임과 짝이 맞아 "흔들림"이 수백~수천 ms로 튑니다(12/30 cam3 offset 130)
- 한 구간만 튀고 나머지 구간이 같은 값이면 맞춤 실패로 보고, 움직임을 넣어 그 구간만 다시 잽니다

```bash
# 팀 GPU 서버 (~/team2-cctv, timing/ 에 probe.py · marker.py 최신본). 터미널 두 개에서 cam3 · cam4 동시에
docker compose -f compose.yaml -f compose.wg.yaml run --rm --no-deps -v "$PWD/timing:/tools:ro" -v "$PWD/timing_out:/out" \
  gst-engine python3 /tools/probe.py --url rtsp://mediamtx:8554/cam3 --seconds 200 --grid --out /out/rx_cam3.csv
```
PC에서 `rx_cam3.csv`를 받아 온 뒤(scp) SSH 터널(`ssh -N -L 19996:10.8.0.2:9996 team2@<서버>`)로 꺼내고 판정합니다.
```powershell
$env:PYTHONIOENCODING="utf-8"
foreach ($c in "cam3","cam4") { foreach ($o in 5,70,130) {
  python infra/scripts/timing/fetch_clip.py --api http://localhost:19996 --path $c --rx timing_out/rx_$c.csv --offset-s $o --duration-s 20 --out timing_out/clip_${c}_$o
  python infra/scripts/timing/analyze.py --rx timing_out/rx_$c.csv --clip timing_out/clip_${c}_$o.csv } }
```
차이가 1프레임(67ms) 안이면 보정 없음(0ms), 넘으면 그 값을 백엔드 `PLAYBACK_OFFSETS_MS`(카메라별 ms)에 넣습니다.

## 결과 기록

| 날짜 | 시험 | 조건 | 결과 |
|---|---|---|---|
| 12/04 | A (5.3) | 로컬 Docker Desktop, 200초 수신, 60초 표식 영상 반복 | 3003프레임, 누락·중복 0, 반복 경계 수신 간격 67~84ms(통과). recv−ts 중앙값 1495ms · P95 2208ms (송출기 RTCP SR 기준이라 실제 지연은 시험 B로 확인) |
| 12/04 | A (5.1) | 같은 기록, 70초 지점부터 20초 녹화본 | 흔들림(P95−P5) 0.6ms. 차이 중앙값 방식1 823ms · 방식2 800ms (로컬 재인코딩 송출 기준. 차이는 시험용 ffmpeg 인코더 지연, 12/14 B 참고) |
| 12/14 | A (로컬) | 로컬 Docker Desktop, 200초, offset 70 | 3003프레임, 누락·중복 0, 반복 경계 59.8~65.5ms, recv−ts 중앙값 753ms. 녹화본 흔들림 0.7ms, 차이 중앙값 방식1 787ms · 방식2 742ms |
| 12/14 | B (로컬) | `send_live.py` 60초 × 3회차 | 누락·중복 0, 반복 경계 74.4 · 65.6ms. T_rx−T_tx 중앙값 14.9ms · P95 21.5ms, T_ref−T_tx 중앙값 2.5ms · P95 6.6ms → 시험 A의 recv−ts 753ms는 시험용 ffmpeg(x264 lookahead) 지연. PC ↔ 컨테이너 시계 차이 수 ms |
| 12/14 | A (GPU 서버) | MediaMTX v1.21.4, `useAbsoluteTimestamp: false`, 서버 NTP 동기화 yes. 컨테이너 안 ffmpeg `-c:v copy` 반복, 200초, offset 5 · 70 · 130 | 3003프레임, 누락·중복 0, 반복 경계 66.7~66.9ms, recv−ts 중앙값 3.9ms · P95 4.5ms. 녹화본 흔들림 0.7ms, 차이 중앙값 방식1 540.3ms · 방식2 533.3ms (세 구간 동일) |
| 12/14 | A 요청 위치 (GPU 서버) | 같은 녹화, offset 70.2 · 70.5 · 70.8 (앞 키프레임과 1200 · 500 · 800ms) | 방식1 540.3ms로 모두 같음. 방식2 533.3 / 500.0 / 533.3ms. 요청 시작 앞 키프레임부터의 프레임은 첫 pts로 몰려 나옴 |
| 12/14 | C (GPU 서버) | 송출기 재시작 후 새 녹화 파일, 100초, offset 70 | 누락·중복 0, recv−ts 3.7ms. 녹화본 흔들림 0.7ms, 차이 중앙값 방식1 541.1ms · 방식2 533.0ms (A와 1ms 안) |
| 12/28 | B (GPU 서버) | 송출 컨테이너(MediaMTX 네트워크 공유, python:3.12-slim + ffmpeg)에서 `send_live.py` 60초 × 10회차, `probe.py` 594초 수신 | 8913프레임, 누락 · 중복 0, 재연결 0, 평균 15.01fps. 반복 경계 66.1~69.4ms. T_rx−T_tx 중앙값 6.4ms · P95 7.6ms, T_ref−T_tx 중앙값 −1.6ms · P95 0.6ms, recv−ts 중앙값 8.0ms · P95 10.3ms → 5.3 통과 |
| 12/30 | A 파일 경계 (GPU 서버) | `timetest` 파일 길이 60초, 90초 수신, offset 5(첫 파일) · 60(두 번째 파일). 기존 송출 옵션 | 차이 중앙값(방식1) 첫 파일 540.4ms · 두 번째 파일 −0.2ms, 흔들림 0.7ms. 누락 · 중복 0, recv−ts 중앙값 2.6ms |
| 12/30 | A 파일 경계 (GPU 서버) | 같은 조건, 송출에 `-readrate_initial_burst 0.001` 추가 | 첫 파일 41.2ms · 두 번째 파일 0.1ms, 흔들림 0.6ms. 누락 · 중복 0, recv−ts 중앙값 2.8ms |
| 12/30 | 실제 영상 (GPU 서버) | cam1 · cam2 영상을 `timetest`로 75초씩 송출, 첫 두 파일의 시작 시각 간격으로 계산 | 첫 파일 차이 cam1 · cam2 모두 옵션 전 500.8ms → 옵션 후 1.7ms |
| 12/30 | 실물 카메라 cam3 (GPU 서버) | grid 맞춤, 200초 수신, offset 5 · 70 · 130 (130은 화면이 멈춰 맞춤 실패 → 움직임 넣고 60초 수신, offset 20 다시) | 3005프레임, 누락 0, 15.01fps. 차이 중앙값(방식1) 0.2 / 0.2 / 0.2ms, 흔들림 0.0ms. recv−ts 중앙값 154ms(다시 잰 것 166ms) |
| 12/30 | 실물 카메라 cam4 (GPU 서버) | grid 맞춤, 200초 수신, offset 5 · 70 · 130 | 3000프레임, 누락 0, 14.99fps. 차이 중앙값(방식1) 17.4 / 18.0 / 18.8ms, 흔들림 0.9~1.1ms. recv−ts 중앙값 14.2ms · P95 34.6ms |

**5.1 판정(12/30 갱신, cam1 · cam2 · 배포 경로): 송출 옵션 `-readrate_initial_burst 0.001` 적용 + 보정 없음(0ms) = A안, 방식1 기준.**
엔진 ts = 요청 시작 + 녹화본 pts. 첫 파일과 다음 파일 모두 1프레임(67ms) 안입니다.

- 12/14 판정(고정 보정값 −540ms)은 쓰지 않습니다. 첫 녹화 파일에서만 잰 값이고, 다음 파일부터는 차이가 0이라 빼면 오히려 540ms 어긋납니다.
- 원인: `ffmpeg -re`가 시작할 때 처음 0.5초 분량을 한꺼번에 보냅니다(`-readrate_initial_burst` 기본값 0.5). MediaMTX는 첫 프레임 도착 시각을 파일 시작 시각으로 정하고 이후를 영상 간격대로 이어 붙여서, 첫 파일의 시각이 0.5초 늦습니다. 엔진 ts는 도착 시각과 맞아 정확합니다.
- 표식 영상에서는 첫 프레임의 TCP 전송 대기 약 40ms가 더해져 540ms였습니다. 실제 cam1 · cam2 영상은 약 500ms입니다.
- 옵션 값 `0`은 기본값 0.5로 동작하므로 쓰지 않습니다. 옵션 적용 전에 저장된 첫 파일(송출 시작 후 약 1시간)은 0.5초 늦은 채로 남습니다.

요청 시작 앞 키프레임부터 붙는 프레임(첫 pts에 몰린 프레임)은 bbox 매칭에서 뺍니다.
cam3 · cam4(실제 카메라)는 이 ffmpeg를 거치지 않아 따로 쟀고(12/30, 위 "실물 카메라 시험"), 차이가 cam3 0.2ms · cam4 약 18ms로 1프레임 안이라 **cam1~cam4 모두 보정 없음(0ms)**입니다.
cam3는 수신 지연(recv−ts)이 약 160ms로 다른 카메라보다 커서 알림이 0.15초쯤 늦게 뜹니다(녹화본 시각과는 관계없음).

결과는 MQTT 메시지 규격서 1.2 "녹화본 검증" 행과 6.2 #1, 영상 스트림 명세서 5장 · 6.1에 옮기고, 보정값은 백엔드 설정값으로 넘깁니다.
