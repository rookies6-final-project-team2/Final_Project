"""
시험 B용 송출기: 표식을 실시간으로 그려 ffmpeg로 RTSP 게시하고, 프레임마다 송출 시각(T_tx)을 남긴다.
호스트 PC에서 실행 (python + numpy, ffmpeg).

  python infra/scripts/timing/send_live.py --url rtsp://localhost:8554/timetest \
      --cycle-seconds 60 --cycles 3 --out timing_out/tx_B.csv

- 송출 규격은 make_marker_video.py와 같고, 지연을 정확히 재려고 -tune zerolatency를 쓴다
  (x264 lookahead 버퍼가 있으면 '파이프에 쓴 시각'과 '실제 전송 시각'이 수백 ms 벌어짐).
- 회차(cycle)마다 frame_no를 0부터 다시 세고 cycle 값을 표식에 함께 넣는다.
CSV 열: cycle, frame_no, tx_ms
"""
import argparse
import csv
import os
import subprocess
import time

import marker

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="rtsp://localhost:8554/timetest")
ap.add_argument("--cycle-seconds", type=int, default=60)
ap.add_argument("--cycles", type=int, default=3)
ap.add_argument("--fps", type=int, default=15)
ap.add_argument("--width", type=int, default=1280)
ap.add_argument("--height", type=int, default=720)
ap.add_argument("--out", default="timing_out/tx_B.csv")
a = ap.parse_args()

cmd = [
    "ffmpeg", "-loglevel", "error",
    "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{a.width}x{a.height}", "-r", str(a.fps), "-i", "-",
    "-c:v", "libx264", "-profile:v", "baseline", "-bf", "0", "-tune", "zerolatency",
    "-g", str(a.fps), "-keyint_min", str(a.fps), "-sc_threshold", "0",
    "-b:v", "2000k", "-maxrate", "2000k", "-bufsize", "4000k",
    "-pix_fmt", "yuv420p", "-an", "-f", "rtsp", "-rtsp_transport", "tcp", a.url,
]
os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
f = open(a.out, "w", newline="")
w = csv.writer(f)
w.writerow(["cycle", "frame_no", "tx_ms"])

p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
per = a.cycle_seconds * a.fps
period = 1.0 / a.fps
t0 = time.perf_counter()
k = 0
try:
    for c in range(a.cycles):
        for n in range(per):
            img = marker.background(a.width, a.height, k)
            marker.draw(img, n, c)
            # 1배속 유지: k번째 프레임은 t0 + k/fps에 내보냄 (-re와 같은 역할)
            wait = t0 + k * period - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
            p.stdin.write(img.tobytes())
            p.stdin.flush()
            w.writerow([c, n, round(time.time() * 1000, 1)])
            k += 1
        print(f"[send] 회차 {c} 끝 ({per}프레임)", flush=True)
finally:
    p.stdin.close()
    p.wait()
    f.close()
