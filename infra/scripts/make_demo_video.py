"""시연용 송출 영상 만들기 (WBS 3.4)

원본 영상을 영상 스트림 명세서 v0.6 4장 공통 출력 규격으로 바꾼다.
  - 구간 자르기 (--ss, --to): 반복 경계가 사람이 없는 장면이 되도록 자름
  - 재인코딩: H.264 Constrained Baseline, B-frame 없음, 키프레임 1초, 15fps, 영상 트랙 1개 (오디오 없음)
  - 얼굴 블러 (--blur): 사람 탐지(YOLO) 후 자세 추정(YOLO pose)의 눈 · 코 · 귀 위치로 얼굴만 흐리게 함
    (얼굴 점을 못 찾으면 사람 박스 위쪽을 머리로 어림)
  - 번호판 블러 (--annot): 영상별 블러 위치 파일(JSON)에 적은 번호판 위치를 흐리게 함
    (번호판 전용 탐지 모델이 없어 사람이 위치를 확인해 적음. 파일 형식은 load_annot 참고)
  - ffprobe 기록: <출력>.ffprobe.json 저장 + 규격 확인 결과 출력
  - 반복 경계 확인 (--check-edges): 첫 1초 · 마지막 1초에 사람이 있는지 셈

사용 예 (저장소 루트, Git Bash):
    python infra/scripts/make_demo_video.py 원본.mp4 videos/demo/demo_cam1.mp4 --ss 12 --to 72 --blur --check-edges
    python infra/scripts/make_demo_video.py 원본.mp4 videos/demo/demo_cam1.mp4 --ss 150 --to 301.5 --blur --annot infra/demo/trespass03_blur.json --check-edges
    python infra/scripts/make_demo_video.py videos/demo/demo_cam1.mp4 --probe-only

필요한 것: ffmpeg · ffprobe (PATH), --blur · --check-edges 는 추가로 pip install ultralytics opencv-python
영상 파일은 저장소에 올리지 않는다 (명세서 0장 영상 취급, .gitignore 의 videos/ · *.mp4).
"""

import argparse
import json
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path


def need(tool: str) -> str:
    path = shutil.which(tool)
    if not path:
        sys.exit(f"[error] {tool} 를 찾을 수 없습니다. ffmpeg 를 설치하고 PATH 에 추가하세요")
    return path


def video_filter(width: int, height: int, fps: int) -> str:
    # 비율을 유지한 채 width x height 안에 맞추고 남는 부분은 검은 여백 (ROI 좌표가 송출 화면 기준이라 크기를 고정)
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p"
    )


def encode_args(fps: int, bitrate: str) -> list:
    # -profile:v baseline 은 x264 에서 Constrained Baseline 으로 나옴 (B-frame 없음)
    # -g · -keyint_min = fps → 키프레임 1초, -sc_threshold 0 → 장면 전환 키프레임을 끄고 간격 고정
    return [
        "-an", "-c:v", "libx264", "-preset", "medium",
        "-profile:v", "baseline", "-level:v", "3.1" if bitrate_kbps(bitrate) <= 2000 else "4.0",
        "-bf", "0", "-g", str(fps), "-keyint_min", str(fps), "-sc_threshold", "0",
        "-b:v", bitrate, "-maxrate", bitrate, "-bufsize", bitrate_x2(bitrate),
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
    ]


def bitrate_kbps(b: str) -> int:
    b = b.lower()
    return int(float(b[:-1]) * 1000) if b.endswith("m") else int(float(b.rstrip("k")))


def bitrate_x2(b: str) -> str:
    return f"{bitrate_kbps(b) * 2}k"


def trim_args(ss, to) -> list:
    args = []
    if ss is not None:
        args += ["-ss", str(ss)]
    if to is not None:
        args += ["-to", str(to)]
    return args


def make_plain(a) -> None:
    cmd = [need("ffmpeg"), "-hide_banner", "-loglevel", "warning", "-y",
           *trim_args(a.ss, a.to), "-i", a.input, "-map", "0:v:0",
           "-vf", video_filter(a.width, a.height, a.fps), *encode_args(a.fps, a.bitrate), a.output]
    print("[run]", " ".join(cmd))
    subprocess.run(cmd, check=True)


def load_annot(path):
    """영상별 블러 위치 파일 (좌표는 출력 화면 픽셀, 시각은 자른 뒤 영상 기준 초)

    {
      "plates": [ {"name": "검정 승용차", "keys": [[t, x1, y1, x2, y2], ...]}, ... ],
      "ignore_person": [[x1, y1, x2, y2], ...]
    }
    plates: 키 사이는 직선으로 이어서(보간) 매 프레임 위치를 구함. 첫 키 이전 · 마지막 키 이후는 블러하지 않음
    ignore_person: 사람으로 잘못 잡히는 고정 물체 자리. 이 박스와 IoU 0.5 이상 겹치는 사람 탐지는 버림
    """
    if not path:
        return {"plates": [], "ignore_person": []}
    if not Path(path).is_file():
        sys.exit(f"[error] 블러 위치 파일이 없습니다: {path} (프로젝트 파일 demo-video/ 의 *_blur.json 을 이 위치에 두세요)")
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    for tr in d.get("plates", []):
        tr["keys"] = sorted(tr["keys"])
    return {"plates": d.get("plates", []), "ignore_person": d.get("ignore_person", [])}


def plate_boxes(annot, t, fps):
    out = []
    for tr in annot["plates"]:
        k = tr["keys"]
        if not (k[0][0] - 0.5 / fps <= t <= k[-1][0] + 0.5 / fps):
            continue
        if t <= k[0][0] or len(k) == 1:
            out.append(k[0][1:] if t <= k[0][0] else k[-1][1:])
            continue
        for a, b in zip(k, k[1:]):
            if t <= b[0]:
                r = (t - a[0]) / (b[0] - a[0]) if b[0] > a[0] else 1.0
                out.append([a[i] + (b[i] - a[i]) * r for i in range(1, 5)])
                break
        else:
            out.append(k[-1][1:])
    return out


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def is_ignored(box, annot):
    return any(iou(box, g) >= 0.5 for g in annot["ignore_person"])


def face_from_keypoints(kp, kc, box, thr=0.35):
    """자세 추정(pose) 키포인트로 얼굴 영역을 구함. 코 · 눈 · 귀(0~4번) 중 보이는 점을 감싸는 정사각형을
    어깨 폭(5 · 6번)으로 크기를 보정해 넓힘. 얼굴 점이 하나도 없으면 None"""
    x1, y1, x2, y2 = box
    bw, bh = x2 - x1, y2 - y1
    head = [kp[i] for i in range(5) if kc[i] > thr]
    sh = [kp[i] for i in (5, 6) if kc[i] > thr]
    if not head:
        # 얼굴 점은 없고 어깨만 보임(고개를 돌렸거나 화면 가장자리): 머리는 어깨 바로 위에 있음
        if not sh:
            return None
        cx = sum(p[0] for p in sh) / len(sh)
        sy = min(p[1] for p in sh)
        sw = abs(sh[0][0] - sh[1][0]) if len(sh) == 2 else 0
        size = min(max(sw * 1.1, bh * 0.2 if bw / max(bh, 1) <= 0.7 else bh * 0.35, 14), max(bw, bh) * 0.6)
        return [cx - size * 0.6, sy - size * 1.25, cx + size * 0.6, sy + size * 0.1]
    xs, ys = [p[0] for p in head], [p[1] for p in head]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    size = max(max(xs) - min(xs), max(ys) - min(ys)) * 2.0
    if len(sh) == 2:
        size = max(size, ((sh[0][0] - sh[1][0]) ** 2 + (sh[0][1] - sh[1][1]) ** 2) ** 0.5 * 0.8)
    # 옆모습 · 뒷모습이라 얼굴 점이 1~2개뿐이면 점이 머리 한쪽(귀)에 치우쳐 있어 크게 잡음
    # 서 있는 사람(박스가 세로로 긺)은 머리 높이가 박스 높이의 약 1/5
    standing = bw / max(bh, 1) <= 0.7
    size = max(size, 12, min(bw, bh) * 0.3, bh * 0.2 if standing else 0)
    if len(head) <= 2:
        size *= 1.3
    size = min(size, max(bw, bh) * 0.6)
    # 얼굴 점은 눈 · 코 높이라 정수리(모자)까지 덮게 위로 더 올림
    return [cx - size / 2, cy - size * 0.65, cx + size / 2, cy + size * 0.5]


def head_from_box(box, a, h):
    """키포인트가 없을 때(뒤돌아 있음, 너무 작음 등) 사람 박스 위쪽으로 머리 영역을 어림"""
    x1, y1, x2, y2 = box
    bw, bh = x2 - x1, y2 - y1
    if y2 >= h - 2:
        # 화면 아래로 나가며 몸이 잘린 사람: 박스 높이가 줄어 박스 폭 기준 높이와 비교해 큰 쪽
        head_h = min(bh, max(bh * a.head_ratio, bw * 0.6))
    elif bw / max(bh, 1) > a.squat_aspect:
        # 쭈그려 앉은 사람: 얼굴이 박스 위쪽 절반까지 내려옴
        head_h = bh * a.squat_ratio
    else:
        # 멀리 있는 작은 사람(박스 높이 100px 미만)은 박스가 느슨해 비율을 키움
        head_h = bh * (a.head_ratio if bh >= 100 else max(a.head_ratio, 0.32))
    pad = bw * 0.05
    return [x1 - pad, y1 - bh * 0.03, x2 + pad, y1 + head_h]


def make_blur(a) -> None:
    import cv2
    import numpy as np
    from ultralytics import YOLO

    annot = load_annot(a.annot)  # 파일이 없으면 영상 처리 전에 멈춤
    model = YOLO(a.model)
    pose = YOLO(a.pose_model) if a.pose_model else None
    w, h = a.width, a.height
    frame_bytes = w * h * 3

    dec = subprocess.Popen(
        [need("ffmpeg"), "-hide_banner", "-loglevel", "error", *trim_args(a.ss, a.to), "-i", a.input,
         "-map", "0:v:0", "-vf", video_filter(w, h, a.fps).replace("format=yuv420p", "format=bgr24"),
         "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
        stdout=subprocess.PIPE)
    enc = subprocess.Popen(
        [need("ffmpeg"), "-hide_banner", "-loglevel", "warning", "-y",
         "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(a.fps), "-i", "-",
         *encode_args(a.fps, a.bitrate), a.output],
        stdin=subprocess.PIPE)

    recent = []  # (사람 박스, 블러 영역, 탐지를 놓친 프레임 수, 얼굴 점으로 찾은 뒤 지난 프레임 수)
    n = blurred = 0

    def blur_box(frame, x1, y1, x2, y2):
        x1, y1 = int(max(0, x1)), int(max(0, y1))
        x2, y2 = int(min(w, x2)), int(min(h, y2))
        if x2 - x1 < 2 or y2 - y1 < 2:
            return 0
        roi = frame[y1:y2, x1:x2]
        k = max(3, (min(roi.shape[:2]) // 2) | 1)
        frame[y1:y2, x1:x2] = cv2.GaussianBlur(roi, (k, k), 0)
        return 1

    while True:
        buf = dec.stdout.read(frame_bytes)
        if len(buf) < frame_bytes:
            break
        frame = np.frombuffer(buf, np.uint8).reshape(h, w, 3).copy()
        r = model.predict(frame, classes=[0], conf=a.conf, imgsz=a.imgsz, verbose=False)[0]
        now = [b for b in r.boxes.xyxy.tolist() if not is_ignored(b, annot)]
        kps = []
        if pose is not None and now:
            pr = pose.predict(frame, conf=0.1, imgsz=a.imgsz, verbose=False)[0]
            if pr.keypoints is not None:
                kps = list(zip(pr.boxes.xyxy.tolist(), pr.keypoints.xy.tolist(), pr.keypoints.conf.tolist()))
        faces = []
        for b in now:
            m = max(kps, key=lambda k: iou(b, k[0]), default=None)
            matched = m is not None and iou(b, m[0]) >= 0.4
            fb = face_from_keypoints(m[1], m[2], b) if matched else None
            good = matched and max(m[2][:5]) > 0.35  # 눈 · 코 · 귀로 찾은 얼굴
            if not good:
                # 이번 프레임에 얼굴 점이 없으면, 최근 hold 프레임 안에 같은 사람에서 찾은 얼굴을 사람 박스가 움직인 만큼 옮겨 씀
                prev = [r for r in recent if r[3] < a.hold and iou(b, r[0]) >= 0.3]
                if prev:
                    pb, pf, _age, since = max(prev, key=lambda r: iou(b, r[0]))
                    dx, dy = (b[0] + b[2] - pb[0] - pb[2]) / 2, b[3] - pb[3]
                    faces.append((b, [pf[0] + dx, pf[1] + dy, pf[2] + dx, pf[3] + dy], since + 1))
                    continue
            faces.append((b, fb or head_from_box(b, a, h), 0 if good else a.hold))
        # 탐지가 한두 프레임 빠져도 얼굴이 드러나지 않게, 이번 프레임에 이어지는 박스가 없는 이전 블러 영역만 최대 hold 프레임 유지
        # (최근 N프레임 박스를 모두 겹쳐 그리면 움직이는 사람 뒤로 블러가 길게 끌려서 이렇게 함)
        kept = [(b, fb, age + 1, since) for b, fb, age, since in recent
                if age + 1 < a.hold and all(iou(b, c) < 0.1 for c in now)]
        recent = [(b, fb, 0, since) for b, fb, since in faces] + kept
        for _b, fb, _age, _since in recent:
            blurred += blur_box(frame, *fb)
        # 번호판: 블러 위치 파일의 위치를 보간해 가림 (상하좌우 plate_pad 비율 + 2px 여유)
        for x1, y1, x2, y2 in plate_boxes(annot, n / a.fps, a.fps):
            px, py = (x2 - x1) * a.plate_pad + 2, (y2 - y1) * a.plate_pad + 2
            blurred += blur_box(frame, x1 - px, y1 - py, x2 + px, y2 + py)
        enc.stdin.write(frame.tobytes())
        n += 1
        if n % (a.fps * 10) == 0:
            print(f"[blur] {n} 프레임 처리")
    enc.stdin.close()
    dec.wait()
    if enc.wait() != 0:
        sys.exit("[error] 인코딩 실패")
    print(f"[blur] 총 {n} 프레임, 블러 영역 {blurred}개")


def probe(path: str, fps: int) -> bool:
    out = subprocess.run(
        [need("ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
        check=True, capture_output=True, text=True).stdout
    info = json.loads(out)
    # 키프레임 간격: 패킷의 K 플래그 시각
    pk = subprocess.run(
        [need("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags",
         "-of", "csv=p=0", path], check=True, capture_output=True, text=True).stdout.split()
    keys = [float(l.split(",")[0]) for l in pk if "K" in l.split(",")[1]]
    gaps = sorted({round(b - a, 3) for a, b in zip(keys, keys[1:])})
    info["keyframe_interval_s"] = gaps
    Path(path + ".ffprobe.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")

    v = [s for s in info["streams"] if s["codec_type"] == "video"]
    others = [s["codec_type"] for s in info["streams"] if s["codec_type"] != "video"]
    s = v[0]
    real_fps = float(Fraction(s["avg_frame_rate"]))
    checks = [
        ("영상 트랙 1개 · 오디오 없음", len(v) == 1 and not others, f"video={len(v)} 그 외={others or '없음'}"),
        ("코덱 H.264 Constrained Baseline", s["codec_name"] == "h264" and s.get("profile") == "Constrained Baseline",
         f'{s["codec_name"]} {s.get("profile")}'),
        ("B-frame 없음", s.get("has_b_frames") == 0, f'has_b_frames={s.get("has_b_frames")}'),
        ("해상도 ≤ 1920x1080", s["width"] <= 1920 and s["height"] <= 1080, f'{s["width"]}x{s["height"]}'),
        ("fps ≤ 15", real_fps <= 15.01, f"{real_fps:g} (r_frame_rate={s['r_frame_rate']})"),
        ("키프레임 1초", gaps and max(gaps) <= 1.0 + 1e-6, f"간격 {gaps} 초"),
    ]
    print(f"\n== {path}")
    print(f"   길이 {float(info['format']['duration']):.3f}s, 프레임 {s.get('nb_frames')}, "
          f"비트레이트 {int(info['format']['bit_rate']) // 1000} kbps, pix_fmt {s.get('pix_fmt')}")
    ok = True
    for name, passed, value in checks:
        ok &= bool(passed)
        print(f"   [{'OK' if passed else 'NG'}] {name}: {value}")
    print(f"   ffprobe 기록: {path}.ffprobe.json")
    return ok


def check_edges(path: str, model_path: str, conf: float, imgsz: int, annot=None) -> None:
    import cv2
    from ultralytics import YOLO

    model = YOLO(model_path)
    cap = cv2.VideoCapture(path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); fps = cap.get(cv2.CAP_PROP_FPS) or 15
    span = int(round(fps))
    for name, start in (("첫 1초", 0), ("마지막 1초", max(0, total - span))):
        cap.set(cv2.CAP_PROP_POS_FRAMES, start)
        counts = []
        for _ in range(span):
            ok, f = cap.read()
            if not ok:
                break
            boxes = model.predict(f, classes=[0], conf=conf, imgsz=imgsz, verbose=False)[0].boxes.xyxy.tolist()
            counts.append(len([b for b in boxes if not (annot and is_ignored(b, annot))]))
        print(f"   [{'OK' if counts and max(counts) == 0 else 'NG'}] 반복 경계 {name} 사람 수(프레임별 최대): "
              f"{max(counts) if counts else '-'}")


def main() -> None:
    p = argparse.ArgumentParser(description="시연용 송출 영상 만들기 (WBS 3.4)")
    p.add_argument("input")
    p.add_argument("output", nargs="?")
    p.add_argument("--ss", type=float, help="시작 초 (사람 없는 장면)")
    p.add_argument("--to", type=float, help="끝 초 (사람 없는 장면)")
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--height", type=int, default=720)
    p.add_argument("--fps", type=int, default=15)
    p.add_argument("--bitrate", default="1.8M", help="목표 비트레이트. 명세서 4장 상한은 720p 2 Mbps · 1080p 4 Mbps라 여유를 둠")
    p.add_argument("--blur", action="store_true", help="사람 머리 영역 블러 (+ --annot 의 번호판 위치)")
    p.add_argument("--annot", help="영상별 블러 위치 파일(JSON): 번호판 위치, 사람으로 오인되는 고정 물체 자리")
    p.add_argument("--check-edges", action="store_true", help="첫 · 마지막 1초 사람 수 확인")
    p.add_argument("--probe-only", action="store_true", help="변환 없이 input 의 ffprobe 기록 · 규격 확인만")
    p.add_argument("--model", default="yolo11n.pt", help="사람 탐지 가중치 (팀 v3 best.pt 도 가능)")
    p.add_argument("--conf", type=float, default=0.25)
    p.add_argument("--imgsz", type=int, default=960)
    p.add_argument("--pose-model", default="yolo11n-pose.pt", help="얼굴 위치(눈 · 코 · 귀)를 찾는 자세 추정 가중치. 빈 문자열이면 박스 비율로만 어림")
    p.add_argument("--head-ratio", type=float, default=0.22, help="(키포인트가 없을 때) 박스 높이 중 머리로 볼 비율")
    p.add_argument("--squat-aspect", type=float, default=0.7, help="박스 폭/높이가 이보다 크면 쭈그려 앉은 사람으로 봄")
    p.add_argument("--squat-ratio", type=float, default=0.5, help="쭈그려 앉은 사람 박스 높이 중 머리로 볼 비율")
    p.add_argument("--hold", type=int, default=5, help="탐지를 놓쳤을 때 이전 박스를 몇 프레임까지 유지할지")
    p.add_argument("--plate-pad", type=float, default=0.1, help="번호판 박스를 상하좌우로 몇 비율 넓혀 가릴지")
    a = p.parse_args()

    if a.probe_only:
        ok = probe(a.input, a.fps)
        if a.check_edges:
            check_edges(a.input, a.model, a.conf, a.imgsz, load_annot(a.annot))
        sys.exit(0 if ok else 1)
    if not a.output:
        p.error("output 이 필요합니다 (--probe-only 가 아니면)")
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    make_blur(a) if a.blur else make_plain(a)
    ok = probe(a.output, a.fps)
    if a.check_edges:
        check_edges(a.output, a.model, a.conf, a.imgsz, load_annot(a.annot))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
