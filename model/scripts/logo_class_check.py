"""v7이 사건사고 영상의 화면 가장자리 밝은 물체(처음에는 로고로 판단, IR 반사 나뭇잎 · 반사체)를 어떤 클래스로 잡는지 확인 (WBS 4.9).
logo_frames.txt의 이미지를 conf 0.10으로 예측해, 화면 오른쪽 15% 안에 있는 박스의 클래스·conf를 센다.
  py -3.11 logo_class_check.py --weights <v7 best.pt> --list <logo_frames.txt>
"""
import argparse
from collections import Counter
from ultralytics import YOLO

ap = argparse.ArgumentParser()
ap.add_argument("--weights", required=True)
ap.add_argument("--list", required=True)
ap.add_argument("--conf", type=float, default=0.10)
a = ap.parse_args()
m = YOLO(a.weights)
paths = [p.strip() for p in open(a.list, encoding="utf-8") if p.strip()]
cnt, confs = Counter(), {}
for p in paths:
    r = m.predict(p, imgsz=960, conf=a.conf, verbose=False)[0]
    W = r.orig_shape[1]
    site = "R00003" if "R00003" in p else "R00007"
    edge = [(m.names[int(c)], float(s)) for b, c, s in zip(r.boxes.xyxy.tolist(), r.boxes.cls.tolist(), r.boxes.conf.tolist())
            if b[0] >= W * 0.85]
    if not edge:
        cnt[(site, "가장자리 박스 없음")] += 1
    for name, s in edge:
        cnt[(site, name)] += 1
        confs.setdefault((site, name), []).append(s)
for k, v in sorted(cnt.items()):
    c = confs.get(k, [])
    print(k[0], k[1], v, f"conf 중앙값 {sorted(c)[len(c)//2]:.2f}" if c else "")
