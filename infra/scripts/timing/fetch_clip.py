"""
녹화본 꺼내기 + 프레임별 표식 읽기 (5.1 녹화본 시간축 검증, 호스트 PC에서 실행)
필요: python + numpy, ffmpeg/ffprobe, MediaMTX Playback API(9996)

  python infra/scripts/timing/fetch_clip.py --rx timing_out/rx_A.csv --path timetest \
      --offset-s 70 --duration-s 20 --out timing_out/clip_A

--rx의 첫 ntp 시각에서 --offset-s 초 뒤부터 --duration-s 초를 Playback API로 요청한다.
(기본 70초: 60초 영상 기준 두 번째 회차 안쪽)
요청 시각을 직접 주려면 --start-ms (UTC epoch ms).

결과
  {out}.mp4      : Playback API가 준 원본
  {out}.csv      : 녹화본 프레임별 pts_ms, marker_frame, marker_cycle, grid (+ req_start_ms)
  {out}_list.json: /list 응답 (segment 시작 시각 기록용)
"""
import argparse
import csv
import json
import subprocess
import urllib.request
from datetime import datetime, timezone

import numpy as np

import marker

ap = argparse.ArgumentParser()
ap.add_argument("--api", default="http://localhost:9996")
ap.add_argument("--path", default="timetest")
ap.add_argument("--rx", help="probe.py CSV (요청 시작 시각 계산용)")
ap.add_argument("--start-ms", type=int)
ap.add_argument("--offset-s", type=float, default=70)
ap.add_argument("--duration-s", type=float, default=20)
ap.add_argument("--out", default="timing_out/clip_A")
a = ap.parse_args()

if a.start_ms is None:
    with open(a.rx) as f:
        first = next(int(r["ts_ms"]) for r in csv.DictReader(f) if r["ts_ms"])
    a.start_ms = first + int(a.offset_s * 1000)


def rfc3339(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


with urllib.request.urlopen(f"{a.api}/list?path={a.path}") as r:
    listing = json.load(r)
json.dump(listing, open(f"{a.out}_list.json", "w"), indent=2)
print("[list]", json.dumps(listing)[:300])

url = f"{a.api}/get?path={a.path}&start={rfc3339(a.start_ms)}&duration={a.duration_s}&format=fmp4"
print("[get]", url)
with urllib.request.urlopen(url) as r, open(f"{a.out}.mp4", "wb") as f:
    f.write(r.read())

# 프레임별 pts (녹화 파일 안의 시각)
pts = subprocess.run(
    ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time,best_effort_timestamp_time",
     "-of", "csv=p=0", f"{a.out}.mp4"], capture_output=True, text=True, check=True).stdout.split()
pts_ms = []
for line in pts:
    v = [x for x in line.split(",") if x not in ("", "N/A")]
    pts_ms.append(float(v[0]) * 1000 if v else None)

wh = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                     "-of", "csv=p=0", f"{a.out}.mp4"], capture_output=True, text=True, check=True).stdout.strip()
W, H = map(int, wh.split(",")[:2])
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f"{a.out}.mp4", "-fps_mode", "passthrough", "-f", "rawvideo",
                      "-pix_fmt", "bgr24", "-"], capture_output=True, check=True).stdout
n = len(raw) // (W * H * 3)
frames = np.frombuffer(raw[: n * W * H * 3], np.uint8).reshape(n, H, W, 3)

with open(f"{a.out}.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["req_start_ms", "clip_idx", "pts_ms", "marker_frame", "marker_cycle", "grid"])
    for i in range(min(n, len(pts_ms))):
        mk = marker.read(frames[i])
        w.writerow([a.start_ms, i, "" if pts_ms[i] is None else round(pts_ms[i], 1),
                    mk[0] if mk else "", mk[1] if mk else "", marker.grid(frames[i])])
print(f"[clip] {n}프레임 → {a.out}.csv (요청 시작 {rfc3339(a.start_ms)})")
