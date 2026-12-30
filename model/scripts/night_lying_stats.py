"""야간 사람 데이터(night_ir_person)에서 누운 모양 person 박스를 세고 표본 그림을 만든다 (WBS 4.9, B안 1단계).

정답 person 박스의 가로/세로(픽셀) 비율로 구간을 나눠 split별 박스·이미지 수를 aspect_stats.csv에 적고,
박스 목록을 wide_boxes.csv에, 구간마다 무작위 표본 그림(박스 주변을 잘라 4×6장)을 samples/에 저장한다.
원본 라벨은 바꾸지 않는다.

  py -3.11 night_lying_stats.py --root C:/night_ir_person --out <결과 폴더>
"""
import argparse
import csv
import random
from collections import Counter
from pathlib import Path

BINS = [(1.0, 1.3), (1.3, 1.6), (1.6, 2.0), (2.0, 2.5), (2.5, 99.0)]
EXTS = (".jpg", ".jpeg", ".png")


def bin_of(r):
    for lo, hi in BINS:
        if lo <= r < hi:
            return f"{lo:.1f}-{hi:.1f}" if hi < 99 else f"{lo:.1f}+"
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="C:/night_ir_person")
    ap.add_argument("--out", required=True)
    ap.add_argument("--splits", default="train,val,test")
    ap.add_argument("--width", type=int, default=1920, help="IR 원본 가로 (픽셀)")
    ap.add_argument("--height", type=int, default=1080, help="IR 원본 세로 (픽셀)")
    ap.add_argument("--samples", type=int, default=24, help="구간별 표본 그림 수")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    import cv2
    import numpy as np

    root, out = Path(a.root), Path(a.out)
    (out / "samples").mkdir(parents=True, exist_ok=True)
    rows = []
    n_img, n_box = Counter(), Counter()
    imgs_bin, boxes_bin = Counter(), Counter()
    for split in a.splits.split(","):
        ldir = root / "labels" / split
        files = sorted(ldir.glob("*.txt"))
        print(f"{split}: 라벨 {len(files)}개", flush=True)
        for i, lf in enumerate(files, 1):
            n_img[split] += 1
            seen = set()
            for j, line in enumerate(lf.read_text(encoding="utf-8").split("\n")):
                p = line.split()
                if len(p) < 5:
                    continue
                n_box[split] += 1
                cx, cy, w, h = (float(v) for v in p[1:5])
                if h <= 0:
                    continue
                r = w * a.width / (h * a.height)
                b = bin_of(r)
                if b is None:
                    continue
                boxes_bin[(split, b)] += 1
                seen.add(b)
                rows.append([split, lf.stem, j, f"{r:.2f}", b, f"{cx:.5f}", f"{cy:.5f}", f"{w:.5f}", f"{h:.5f}"])
            for b in seen:
                imgs_bin[(split, b)] += 1
            if i % 20000 == 0:
                print(f"  {i}/{len(files)}", flush=True)

    with open(out / "wide_boxes.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["split", "file", "box", "가로/세로", "구간", "cx", "cy", "w", "h"])
        w.writerows(rows)

    labels = [bin_of(lo) for lo, _ in BINS]
    with open(out / "aspect_stats.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["split", "이미지", "박스"] + [f"{b} 이미지" for b in labels] + [f"{b} 박스" for b in labels])
        for split in n_img:
            w.writerow([split, n_img[split], n_box[split]]
                       + [imgs_bin[(split, b)] for b in labels] + [boxes_bin[(split, b)] for b in labels])
    print((out / "aspect_stats.csv").read_text(encoding="utf-8-sig"))

    # 구간별 표본 그림: 박스 주변을 잘라 붙인다. 빨강 = 해당 박스
    rnd = random.Random(a.seed)
    tw, th, cols = 320, 200, 4
    for b in labels:
        cand = [r for r in rows if r[4] == b]
        pick = rnd.sample(cand, min(a.samples, len(cand)))
        sheet = np.zeros((th * ((len(pick) + cols - 1) // cols), tw * cols, 3), np.uint8)
        for k, r in enumerate(pick):
            ip = next((root / "images" / r[0] / (r[1] + e) for e in EXTS
                       if (root / "images" / r[0] / (r[1] + e)).exists()), None)
            if ip is None:
                continue
            img = cv2.imdecode(np.fromfile(str(ip), dtype=np.uint8), cv2.IMREAD_COLOR)
            H, W = img.shape[:2]
            cx, cy, bw, bh = (float(v) for v in r[5:9])
            x1, y1, x2, y2 = int((cx - bw / 2) * W), int((cy - bh / 2) * H), int((cx + bw / 2) * W), int((cy + bh / 2) * H)
            cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 2)
            s = int(max(x2 - x1, y2 - y1) * 1.5) + 60
            mx, my = (x1 + x2) // 2, (y1 + y2) // 2
            crop = img[max(0, my - s * 5 // 8):min(H, my + s * 5 // 8), max(0, mx - s):min(W, mx + s)]
            crop = cv2.resize(crop, (tw, th))
            cv2.putText(crop, f"{r[0]} {r[3]}", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
            sheet[(k // cols) * th:(k // cols + 1) * th, (k % cols) * tw:(k % cols + 1) * tw] = crop
        ok, buf = cv2.imencode(".jpg", sheet)
        if ok:
            buf.tofile(str(out / "samples" / f"aspect_{b}.jpg"))
    print(f"\n저장: {out}")


if __name__ == "__main__":
    main()
