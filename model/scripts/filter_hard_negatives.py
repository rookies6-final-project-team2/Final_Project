"""
하드 네거티브 후보(fp_boxes.csv)에서 라벨이 빠진 실제 사람일 가능성이 있는 프레임을 걸러낸다.

왜: AI Hub 야간 IR 라벨에 사람이 빠진 프레임이 있어서, 정답과 안 겹친 예측 박스 중 상당수가 실제 사람이었다
    (conf 0.40 이상은 절반 가까이). 이런 프레임을 그대로 학습하면 모델이 누운 사람 · 작은 사람을 배경으로 배운다.

거르는 기준 (박스 하나라도 걸리면 그 프레임 전체를 뺀다):
  1) conf >= 0.40
  2) 같은 영상(시퀀스)의 앞뒤 ±10 프레임 라벨에 비슷한 위치의 정답 박스가 있음 → 그 프레임에서만 라벨이 빠진 사람일 가능성
  3) 즉시판정 평가셋에 쓴 시퀀스 (평가셋과 학습 데이터가 겹치지 않게)

실행 (PowerShell, fall_2class_scripts 폴더):
  py -3.11 filter_hard_negatives.py --fp C:/Users/syyun/Documents/Final_Project/model/runs/detect/hard_neg_v7/fp_boxes.csv ^
     --images C:/night_ir_2class/images/train --quick D:/Data/vlm_eval_quick/manifest.csv ^
     --out C:/Users/syyun/Documents/Final_Project/model/runs/detect/hard_neg_v7/filter
결과: <out>/keep.txt (학습에 넣을 이미지 경로), drop.csv (뺀 프레임과 이유), summary.txt, check_00~.jpg (남긴 박스 확대 96개, 검수용)
"""
import argparse, csv, os, random, re
from collections import defaultdict
import cv2
import numpy as np


def imread(path):
    # 한글 경로는 cv2.imread가 못 읽어서 바이트로 읽은 뒤 디코딩
    try:
        return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    except Exception:
        return None


def seq_idx(name):
    m = re.match(r"(.*)_(\d+)\.(jpg|png|txt)$", name)
    return (m.group(1), int(m.group(2))) if m else (name, -1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fp", required=True)
    ap.add_argument("--images", required=True)
    ap.add_argument("--quick", default="", help="즉시판정 manifest.csv (여기 쓴 시퀀스는 뺌)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--conf-max", type=float, default=0.40)
    ap.add_argument("--window", type=int, default=10)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    labdir = a.images.replace("/images/", "/labels/").replace("\\images\\", "\\labels\\")

    rows = list(csv.DictReader(open(a.fp, encoding="utf-8-sig")))
    seqs_needed = {seq_idx(x["이미지"])[0] for x in rows}
    lab = defaultdict(dict)  # seq -> idx -> [boxes(norm cx,cy,w,h)]
    for n in os.listdir(labdir):
        s, i = seq_idx(n)
        if s not in seqs_needed: continue
        bs = []
        for line in open(os.path.join(labdir, n), encoding="utf-8"):
            p = line.split()
            if len(p) >= 5: bs.append(tuple(map(float, p[1:5])))
        lab[s][i] = bs

    quick = set()
    if a.quick and os.path.exists(a.quick):
        for x in csv.DictReader(open(a.quick, encoding="utf-8-sig")):
            n = re.sub(r"^q\d+_", "", os.path.basename(x["image"]))
            quick.add(seq_idx(n)[0])

    size = {}
    reason = defaultdict(set)
    frames = defaultdict(list)
    for x in rows:
        name = x["이미지"]; s, i = seq_idx(name); frames[name].append(x)
        if s not in size:
            im = imread(os.path.join(a.images, name))
            if im is None: raise SystemExit(f"이미지를 못 읽음: {name}")
            size[s] = im.shape[1::-1]
        W, H = size[s]
        x1, y1, x2, y2 = (float(x[k]) for k in ("x1", "y1", "x2", "y2"))
        cx, cy, bw, bh = (x1 + x2) / 2 / W, (y1 + y2) / 2 / H, (x2 - x1) / W, (y2 - y1) / H
        if float(x["conf"]) >= a.conf_max: reason[name].add("conf")
        if s in quick: reason[name].add("즉시판정")
        for j in range(i - a.window, i + a.window + 1):
            if j == i: continue
            for gx, gy, gw, gh in lab[s].get(j, []):
                if abs(gx - cx) < max(gw, bw, 0.02) and abs(gy - cy) < max(gh, bh, 0.04):
                    reason[name].add("앞뒤 프레임에 정답"); break

    keep = [n for n in frames if not reason[n]]
    with open(os.path.join(a.out, "keep.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(os.path.join(a.images, n).replace("\\", "/") for n in sorted(keep)) + "\n")
    with open(os.path.join(a.out, "drop.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["이미지", "이유"])
        for n in sorted(frames):
            if reason[n]: w.writerow([n, " · ".join(sorted(reason[n]))])
    cnt = defaultdict(int)
    for n in frames:
        for r in reason[n]: cnt[r] += 1
    kb = sum(len(frames[n]) for n in keep)
    summ = [f"후보 프레임 {len(frames)}장 (박스 {len(rows)}개)",
            f"남긴 프레임 {len(keep)}장 (박스 {kb}개)",
            "뺀 이유 (겹쳐 셈): " + ", ".join(f"{k} {v}" for k, v in cnt.items())]
    open(os.path.join(a.out, "summary.txt"), "w", encoding="utf-8").write("\n".join(summ) + "\n")
    print("\n".join(summ))

    random.seed(0)
    boxes = [(n, x) for n in keep for x in frames[n]]
    pick = random.sample(boxes, min(96, len(boxes)))
    tiles = []
    for n, x in pick:
        im = imread(os.path.join(a.images, n))
        if im is None: continue
        h, w = im.shape[:2]; x1, y1, x2, y2 = (int(float(x[k])) for k in ("x1", "y1", "x2", "y2"))
        s = max(x2 - x1, y2 - y1) * 2 + 60; cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        X1, Y1 = max(0, cx - s // 2), max(0, cy - s // 2); X2, Y2 = min(w, cx + s // 2), min(h, cy + s // 2)
        c = im[Y1:Y2, X1:X2].copy(); cv2.rectangle(c, (x1 - X1, y1 - Y1), (x2 - X1, y2 - Y1), (0, 0, 255), 2)
        c = cv2.resize(c, (256, 256)); cv2.putText(c, f"{float(x['conf']):.2f}", (3, 14), 0, 0.45, (0, 255, 255), 1)
        tiles.append(c)
    for k in range(0, len(tiles), 48):
        g = tiles[k:k + 48] + [np.zeros((256, 256, 3), np.uint8)] * (48 - len(tiles[k:k + 48]))
        S = np.vstack([np.hstack(g[j:j + 8]) for j in range(0, 48, 8)])
        cv2.imencode('.jpg', S)[1].tofile(os.path.join(a.out, f"check_{k // 48:02d}.jpg"))


if __name__ == "__main__":
    main()
