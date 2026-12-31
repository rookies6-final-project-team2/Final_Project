"""클래스 무관 평가(eval6_<모델>_<데이터>_agnostic/predictions.json)에서 conf 0.10 오탐을 나눠 본다 (WBS 4.9, v7 P 하락 원인).

- 중복 오탐: 이미 다른 예측이 맞춘 정답 사람 위에 IoU 0.5 이상으로 또 뜬 박스 (person·fall 두 박스 등)
- 그 밖 오탐: 정답 사람과 겹치지 않는 박스
- 엔진 중복 박스 필터(engine/app/box_filter.py: IoS 0.3 이상 + 세로 겹침 0.8 이상이면 conf 낮은 쪽 버림)를 적용한 뒤 P·R도 함께 계산
정답·이미지 크기는 Ultralytics labels/<split>.cache 에서 읽는다(이미지를 열지 않음).

  python dup_box_check.py --runs <runs/detect> --models v4,v6,v7
"""
import argparse, csv, json, os
from collections import defaultdict
import numpy as np

SETS = {"night": "C:/night_ir_person", "day": "C:/Object Detection/Data/day_cctv", "fall": "D:/Data/fall_2class"}
CONF, IOU_TH, DUP_IOS, DUP_V = 0.10, 0.5, 0.3, 0.8


def iou(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0])); h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    i = w * h
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i
    return i / u if u > 0 else 0


def same_person(a, b):
    w = max(0, min(a[2], b[2]) - max(a[0], b[0])); h = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    small = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    ios = w * h / small if small > 0 else 0
    vo = h / max(min(a[3] - a[1], b[3] - b[1]), 1e-6)
    return ios >= DUP_IOS and vo >= DUP_V


def engine_filter(ps):
    kept = []
    for p in sorted(ps, key=lambda p: -p[4]):
        if not any(same_person(p, k) for k in kept):
            kept.append(p)
    return kept


def score(gts, ps):
    ps = sorted(ps, key=lambda p: -p[4])
    hit = [False] * len(gts)
    tp = dup = other = 0
    for p in ps:
        best, bi = IOU_TH, -1
        for i, g in enumerate(gts):
            if not hit[i]:
                v = iou(p, g)
                if v >= best:
                    best, bi = v, i
        if bi >= 0:
            hit[bi] = True; tp += 1
        elif any(iou(p, g) >= IOU_TH for g in gts):
            dup += 1
        else:
            other += 1
    return tp, dup, other


def load_cache(root, split):
    c = np.load(os.path.join(root, "labels", f"{split}.cache"), allow_pickle=True).item()
    out = {}
    for lb in c["labels"]:
        h, w = lb["shape"]
        st = os.path.splitext(lb["im_file"].replace("\\", "/").rsplit("/", 1)[-1])[0]
        g, seen = [], set()
        for cx, cy, bw, bh in lb["bboxes"]:
            b = ((cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h)
            k = tuple(round(v, 2) for v in b)
            if k not in seen:
                seen.add(k); g.append(b)
        out[st] = g
    return out


ap = argparse.ArgumentParser()
ap.add_argument("--runs", required=True)
ap.add_argument("--models", default="v4,v6,v7")
ap.add_argument("--sets", default="night,day,fall")
ap.add_argument("--map", default="", help="경로 바꾸기 '원래=바꿀,...' (리눅스에서 돌릴 때)")
ap.add_argument("--out", default="")
a = ap.parse_args()
mp = [x.split("=", 1) for x in a.map.split(",") if x]
fix = lambda p: next((p.replace(s, d, 1) for s, d in mp if p.startswith(s)), p)
rows = []
for key in a.sets.split(","):
    gt = load_cache(fix(SETS[key]), "test")
    ngt = sum(len(v) for v in gt.values())
    for m in a.models.split(","):
        pj = os.path.join(a.runs, f"eval6_{m}_{key}_agnostic", "predictions.json")
        if not os.path.exists(pj):
            print("없음", pj); continue
        by = defaultdict(list)
        for r in json.load(open(pj, encoding="utf-8")):
            if r["score"] >= CONF:
                x, y, w, h = r["bbox"]
                by[str(r["image_id"])].append((x, y, x + w, y + h, r["score"]))
        for mode in ("그대로", "엔진 중복 필터"):
            T = D = O = 0
            for st, g in gt.items():
                ps = by.get(st, [])
                if mode != "그대로":
                    ps = engine_filter(ps)
                t, d, o = score(g, ps)
                T += t; D += d; O += o
            n = T + D + O
            row = [m, key, mode, ngt, n, T, D, O, f"{T/max(n,1):.3f}", f"{T/max(ngt,1):.3f}"]
            rows.append(row); print(row, flush=True)
hdr = ["모델", "데이터", "후처리", "정답", "예측(conf>=0.1)", "TP", "중복 오탐", "그 밖 오탐", "P", "R"]
if a.out:
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(hdr); w.writerows(rows)
