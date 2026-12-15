"""
시험용 표식 영상 만들기 (5.1·5.3 공통, 호스트 PC에서 실행. 필요: python + numpy, ffmpeg)

  python infra/scripts/timing/make_marker_video.py --out marker_60s.mp4 --seconds 60

출력은 영상 스트림 명세서 4장 송출 규격과 같다:
H.264 Constrained Baseline, B-frame 없음, 키프레임 1초, 15fps, 1280x720, 오디오 없음.
프레임마다 왼쪽 위에 frame_no(0부터)가 흑백 칸으로 들어간다 (marker.py).
"""
import argparse
import subprocess

import marker

ap = argparse.ArgumentParser()
ap.add_argument("--out", default="marker_60s.mp4")
ap.add_argument("--seconds", type=int, default=60)
ap.add_argument("--fps", type=int, default=15)
ap.add_argument("--width", type=int, default=1280)
ap.add_argument("--height", type=int, default=720)
a = ap.parse_args()

cmd = [
    "ffmpeg", "-y", "-loglevel", "error",
    "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{a.width}x{a.height}", "-r", str(a.fps), "-i", "-",
    "-c:v", "libx264", "-profile:v", "baseline", "-bf", "0",
    "-g", str(a.fps), "-keyint_min", str(a.fps), "-sc_threshold", "0",
    "-b:v", "2000k", "-maxrate", "2000k", "-bufsize", "4000k",
    "-pix_fmt", "yuv420p", "-an", a.out,
]
p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
total = a.seconds * a.fps
for k in range(total):
    img = marker.background(a.width, a.height, k)
    marker.draw(img, k, 0)
    p.stdin.write(img.tobytes())
p.stdin.close()
p.wait()
print(f"생성: {a.out} ({total}프레임, {a.seconds}초)")
