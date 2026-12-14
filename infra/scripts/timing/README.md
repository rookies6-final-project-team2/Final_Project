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

`analyze.py`는 녹화본 재생 시각을 두 방식으로 계산합니다. 백엔드·웹이 실제로 쓸 방식
(`요청 시작 + video.currentTime`)이 어느 쪽인지 정성재·전승호와 맞춘 뒤 그 줄로 판정합니다.
녹화본 mp4(`timing_out/clip_A.mp4`)를 VLC로 열어 표식이 보이는지도 눈으로 한 번 확인합니다.

## 시험 C — 송출기 재시작 후 보정값 재확인 (6.1 "RTSP 재연결 후 구간")

시험 A의 보정값은 송출기(ffmpeg)가 RTCP SR에 넣는 기준 시각에서 나옵니다. 송출기를 다시 켜면 이 값이 달라질 수 있어서,
시험 A의 터미널 1(ffmpeg)을 Ctrl+C로 끄고 다시 켠 뒤 시험 A를 `rx_C.csv`, `clip_C`로 한 번 더 합니다.
보정값(차이 중앙값)이 시험 A와 1프레임(67ms) 안에서 같으면 고정 보정값을 쓸 수 있고, 크게 다르면 B안 검토 대상입니다.

## 결과 기록

| 날짜 | 시험 | 조건 | 결과 |
|---|---|---|---|
| 12/04 | A (5.3) | 로컬 Docker Desktop, 200초 수신, 60초 표식 영상 반복 | 3003프레임, 누락·중복 0, 반복 경계 수신 간격 67~84ms(통과). recv−ts 중앙값 1495ms · P95 2208ms (송출기 RTCP SR 기준이라 실제 지연은 시험 B로 확인) |
| 12/04 | A (5.1) | 같은 기록, 70초 지점부터 20초 녹화본 | 흔들림(P95−P5) 0.6ms. 차이 중앙값 방식1 823ms · 방식2 800ms → **A안 + 고정 보정값**(값은 방식 합의 후 확정) |
| | A 반복 | `--offset-s` 5 · 130 | |
| | B (5.3) | `send_live.py` | |
| | C (6.1) | 송출기 재시작 후 | |
| | cam2 (6.2 #9) | 카메라 설치 후 | |

모든 시험이 끝나면 결과를 MQTT 메시지 규격서 1.2 "녹화본 검증" 행과 6.2 #1, 영상 스트림 명세서 5장 · 6.1에 옮기고, 보정값은 백엔드 설정값으로 넘깁니다.
