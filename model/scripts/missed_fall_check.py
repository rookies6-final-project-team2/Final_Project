"""한 지점(기본 사건사고 R00006 val)에서 v6는 잡고 v7은 놓친 fall을 찾아 원인을 나눈다 (WBS 4.9).

두 모델을 conf 0.10으로 예측(엔진과 같은 방식)하고, 정답 fall 박스마다 IoU 0.5로 맞춘다.
v6만 맞춘 fall 박스에서 v7이 대신 무엇을 냈는지 나눈다.
  - person으로 잡음  : 같은 자리(IoU 0.5 이상)에 v7 person 박스
  - fall 위치 어긋남 : v7 fall 박스가 있으나 IoU 0.1~0.5
  - conf 낮음        : conf 0.10 아래에서는 fall 박스가 있음(0.01까지 확인)
  - 아무것도 없음
결과: <out>/missed.csv, summary.txt, sheet_*.jpg (초록 정답 fall, 파랑 v6 fall, 빨강 v7 박스와 클래스·conf)

  py -3.11 missed_fall_check.py --v6 <v6 best.pt> --v7 <v7 best.pt> --list <by_group/lists/val_event_R00006.txt> --out <결과 폴더>
"""
import argparse, csv, os, random
from collections import Counter
from PIL import Image, ImageDraw
from ultralytics import YOLO

ap = argparse.ArgumentParser()
ap.add_argument("--v6", required=True)
ap.add_argument("--v7", required=True)
ap.add_argument("--list", required=True, help="이미지 경로 목록 txt (eval_fall_by_group.py가 만든 lists/*.txt)")
ap.add_argument("--out", required=True)
ap.add_argument("--conf", type=float, default=0.10)
ap.add_argument("--sheet", type=int, default=24)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
FALL = 1


def iou(p, q):
    w = max(0, min(p[2], q[2]) - max(p[0], q[0])); h = max(0, min(p[3], q[3]) - max(p[1], q[1]))
    i = w * h; u = (p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - i
    return i / u if u > 0 else 0


def gt_falls(img, W, H):
    lab = img.replace("/images/", "/labels/").replace("\\images\\", "\\labels\\").rsplit(".", 1)[0] + ".txt"
    out = []
    if os.path.exists(lab):
        for line in open(lab, encoding="utf-8"):
            p = line.split()
            if len(p) == 5 and int(p[0]) == FALL:
                cx, cy, w, h = map(float, p[1:])
                out.append(((cx - w / 2) * W, (cy - h / 2) * H, (cx + w / 2) * W, (cy + h / 2) * H))
    return out


def boxes(r):
    return [(*b, float(s), int(c)) for b, s, c in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist())]


def matched(g, bs):
    return any(c == FALL and iou(b, g) >= 0.5 for *b, s, c in bs)


paths = [p.strip() for p in open(a.list, encoding="utf-8") if p.strip()]
m6, m7 = YOLO(a.v6), YOLO(a.v7)
rows, kinds, total, hit6, hit7 = [], Counter(), 0, 0, 0
for i, p in enumerate(paths):
    r6 = m6.predict(p, imgsz=960, conf=a.conf, verbose=False)[0]
    r7 = m7.predict(p, imgsz=960, conf=0.01, verbose=False)[0]
    H, W = r6.orig_shape
    b6 = boxes(r6); b7all = boxes(r7); b7 = [b for b in b7all if b[4] >= a.conf]
    for g in gt_falls(p, W, H):
        total += 1
        h6, h7 = matched(g, b6), matched(g, b7)
        hit6 += h6; hit7 += h7
        if not (h6 and not h7):
            continue
        if any(c == 0 and iou(b, g) >= 0.5 for *b, s, c in b7):
            kind = "person으로 잡음"
        elif any(c == FALL and 0.1 <= iou(b, g) < 0.5 for *b, s, c in b7):
            kind = "fall 위치 어긋남"
        elif matched(g, b7all):
            kind = "conf 낮음"
        else:
            kind = "아무것도 없음"
        kinds[kind] += 1
        best7 = max(b7all, key=lambda b: iou(b[:4], g), default=None)
        rows.append([p, kind, *[round(v) for v in g],
                     "" if best7 is None else f"{m7.names[best7[5]]} {best7[4]:.2f} IoU {iou(best7[:4], g):.2f}"])
    if (i + 1) % 200 == 0:
        print(f"{i + 1}/{len(paths)}", flush=True)

with open(os.path.join(a.out, "missed.csv"), "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f); w.writerow(["이미지", "분류", "x1", "y1", "x2", "y2", "v7 가장 가까운 박스"]); w.writerows(rows)
summ = [f"정답 fall {total}개, v6 맞춤 {hit6} (R {hit6/max(total,1):.3f}), v7 맞춤 {hit7} (R {hit7/max(total,1):.3f}), conf {a.conf}",
        f"v6만 맞춘 fall {len(rows)}개: " + ", ".join(f"{k} {v}" for k, v in kinds.most_common()),
        f"v7만 맞춘 fall {hit7 - (hit6 - len(rows))}개"]
open(os.path.join(a.out, "summary.txt"), "w", encoding="utf-8").write("\n".join(summ) + "\n")
print("\n".join(summ))

random.seed(0)
for kind in kinds:
    pick = random.sample([r for r in rows if r[1] == kind], min(a.sheet // max(len(kinds), 1) + 4, kinds[kind]))
    tiles = []
    for r in pick:
        im = Image.open(r[0]).convert("RGB"); d = ImageDraw.Draw(im)
        g = r[2:6]; d.rectangle(g, outline=(0, 255, 0), width=4)
        for *b, s, c in boxes(m6.predict(r[0], imgsz=960, conf=a.conf, verbose=False)[0]):
            if c == FALL:
                d.rectangle(b, outline=(0, 120, 255), width=3)
        for *b, s, c in boxes(m7.predict(r[0], imgsz=960, conf=0.01, verbose=False)[0]):
            if iou(b, g) > 0.1:
                d.rectangle(b, outline=(255, 0, 0), width=3); d.text((b[0], max(0, b[1] - 14)), f"{m7.names[c]} {s:.2f}", fill=(255, 0, 0))
        x1, y1, x2, y2 = g; cx, cy = (x1 + x2) / 2, (y1 + y2) / 2; s_ = max(x2 - x1, y2 - y1) * 2.5 + 80
        crop = im.crop((int(cx - s_), int(cy - s_ * 0.6), int(cx + s_), int(cy + s_ * 0.6))).resize((480, 288))
        tiles.append(crop)
    cols = 4; rws = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (480 * cols, 288 * rws))
    for k, t in enumerate(tiles):
        sheet.paste(t, ((k % cols) * 480, (k // cols) * 288))
    sheet.save(os.path.join(a.out, f"sheet_{kind.replace(' ', '_')}.jpg"), quality=85)
print("그림:", a.out)
