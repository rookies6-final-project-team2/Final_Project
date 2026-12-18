#!/usr/bin/env bash
# 팀 GPU 서버 실제 카메라 수신 · 녹화 상태 확인. 이 폴더에서: bash check.sh (기본 cam3), bash check.sh cam4
# 가상 카메라(cam1 · cam2)도 같은 항목으로 볼 수 있음: bash check.sh cam1
# 출력에 카메라 비밀번호는 나오지 않지만, 붙여 넣기 전에 한 번 훑어보기
cd "$(dirname "$0")"
CAM=${1:-cam3}
API_PASS=$(grep -E '^MTX_API_PASS=' .env 2>/dev/null | head -1 | cut -d= -f2-)
REC_DIR=$(grep -E '^RECORD_DIR=' .env 2>/dev/null | head -1 | cut -d= -f2-)
REC_DIR=${REC_DIR:-./recordings}
C=team2-mediamtx
# 터널 모드(compose.wg.yaml)에서는 8554 · 9996 이 10.8.0.2 에만 열림 → 열려 있는 주소를 고름
PB_HOST=127.0.0.1
docker port $C 9996/tcp 2>/dev/null | grep -q '^10\.8\.0\.2:' && PB_HOST=10.8.0.2

echo "== 1. 컨테이너 상태 (STATUS 가 Up 이면 정상)"
docker ps -a --filter "name=^${C}$" --format '{{.Names}}  {{.Status}}  {{.Ports}}'
echo "restart 정책: $(docker inspect -f '{{.HostConfig.RestartPolicy.Name}}' $C 2>/dev/null)"

echo; echo "== 2. MediaMTX 로그 중 $CAM · 오류 (최근 15줄)"
docker logs --tail 300 $C 2>&1 | grep -E "$CAM|ERR|WAR|listener opened" | tail -15

echo; echo "== 3. API: $CAM 상태 (ready=true, 트랙 H264, bytesReceived 가 다시 실행할 때마다 늘어나면 정상)"
curl -s -u "team2:${API_PASS}" http://127.0.0.1:9997/v3/paths/get/$CAM | python3 -c '
import json,sys
try: d=json.load(sys.stdin)
except Exception: print("API 응답 없음 또는 JSON 아님 (비밀번호 · 컨테이너 확인)"); sys.exit()
if "error" in d: print("API 오류:", d["error"]); sys.exit()
src=d.get("source") or {}
print("ready:", d.get("ready"), "| readyTime:", d.get("readyTime"))
print("source:", src.get("type"), "| tracks:", d.get("tracks"))
print("bytesReceived:", d.get("bytesReceived"), "| readers:", len(d.get("readers") or []))
'

echo; echo "== 4. ffprobe (서버 MediaMTX 경유 $CAM 영상 규격: 해상도, fps, 프로파일, has_b_frames. WebRTC 재생은 has_b_frames=0 이어야 함)"
docker exec $C ffprobe -v error -rtsp_transport tcp -select_streams v:0 \
  -show_entries stream=codec_name,profile,width,height,r_frame_rate,avg_frame_rate,has_b_frames,pix_fmt \
  -of default=nw=1 rtsp://127.0.0.1:8554/$CAM 2>&1 | head -20

echo; echo "== 5. 녹화 파일 (${REC_DIR}/$CAM, 최근 5개. .env 에서 CAMn_RECORD=no 로 끈 카메라는 없음)"
ls -lh --time-style=+%m-%d_%H:%M "${REC_DIR}/$CAM" 2>/dev/null | tail -5 || echo "녹화 폴더 없음 (녹화 꺼짐)"
du -sh "${REC_DIR}" 2>/dev/null

echo; echo "== 6. Playback API 녹화 구간 (${PB_HOST}:9996, 시각은 UTC, 한국 시간 = +9시간)"
curl -s "http://${PB_HOST}:9996/list?path=$CAM" | head -c 600; echo

echo; echo "== 7. 디스크 여유 (녹화 폴더가 있는 곳)"
df -h "${REC_DIR}" 2>/dev/null || df -h .
