"""엔진 쓰러짐 규칙(bbox 가로/세로 비율)과 v7 fall 클래스를 같은 평가셋에서 비교한다 (WBS 4.9).

프레임 단위 비교다(hold_ms 2초 지속 조건은 빼고, 한 장에서 fall로 판정하는지만 본다).
  A  v4 + 규칙      : v4(시연 모델) 박스에 엔진과 같은 중복 박스 제거 → 가장자리 제외 → 비율 >= r 이면 fall
  B  v7 + 규칙      : v7 박스(클래스 무시)에 같은 규칙
  C  v7 fall 클래스 : v7이 fall로 낸 박스 (가장자리 제외 없음)
정답 fall 박스와 IoU 0.5 이상이면 맞춘 것. P = fall 판정 박스 중 정답 fall과 맞는 비율, R = 정답 fall 중 맞춘 비율.
conf 0.10(엔진 min_conf), imgsz 960, 규칙 비율 1.0·1.2(현재 기본값)·1.5.

  py -3.11 rule_vs_class.py --v4 <v4 best.pt> --v7 <v7 best.pt> --root D:/Data/fall_2class_eval_v2 --out <결과 폴더>
결과: <out>/rule_vs_class.csv (split · 지점 · 방식별 P/R, 정답 fall 수)
"""
import argparse, csv, os
from collections import defaultdict

EDGE = 0.01
GROUPS = ["R00006", "R00002", "R00003", "R00007", "cauca"]


def nested_keep(xyxy, conf, ios=0.3, vt=0.8):  # engine/app/box_filter.py 와 같은 규칙
    kept = []
    for i in sorted(range(len(xyxy)), key=lambda k: (-conf[k], k)):
        a = xyxy[i]; drop = False
        for j in kept:
            b = xyxy[j]
            iw = min(a[2], b[2]) - max(a[0], b[0]); ih = min(a[3], b[3]) - max(a[1], b[1])
            if iw <= 0 or ih <= 0:
                continue
            sm = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])); sh = min(a[3] - a[1], b[3] - b[1])
            if sm > 0 and sh > 0 and iw * ih / sm >= ios and ih / sh >= vt:
                drop = True; break
        if not drop:
            kept.append(i)
    return sorted(kept)


def iou(p, q):
    w = max(0, min(p[2], q[2]) - max(p[0], q[0])); h = max(0, min(p[3], q[3]) - max(p[1], q[1]))
    i = w * h; u = (p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - i
    return i / u if u > 0 else 0


def score(preds, gts):
    """preds: fall로 판정한 박스, gts: 정답 fall 박스. (맞춘 정답 수, 맞은 판정 수) — 탐욕 매칭."""
    used, tp = set(), 0
    for p in preds:
        best, bi = 0.5, None
        for k, g in enumerate(gts):
            if k not in used and iou(p, g) >= best:
                best, bi = iou(p, g), k
        if bi is not None:
            used.add(bi); tp += 1
    return len(used), tp


def main():
    from ultralytics import YOLO
    ap = argparse.ArgumentParser()
    ap.add_argument("--v4", required=True)
    ap.add_argument("--v7", required=True)
    ap.add_argument("--root", default="D:/Data/fall_2class_eval_v2")
    ap.add_argument("--out", required=True)
    ap.add_argument("--conf", type=float, default=0.10)
    ap.add_argument("--ratios", type=float, nargs="+", default=[1.0, 1.2, 1.5])
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    m4, m7 = YOLO(a.v4), YOLO(a.v7)
    # acc[(split, group, method)] = [정답 fall 수, 맞춘 정답, 판정 박스 수, 맞은 판정]
    acc = defaultdict(lambda: [0, 0, 0, 0])
    for sp in ("val", "test"):
        idir = os.path.join(a.root, "images", sp)
        files = sorted(os.listdir(idir))
        for n, f in enumerate(files):
            path = os.path.join(idir, f)
            r4 = m4.predict(path, imgsz=960, conf=a.conf, verbose=False)[0]
            r7 = m7.predict(path, imgsz=960, conf=a.conf, verbose=False)[0]
            H, W = r4.orig_shape
            gts = []
            lab = os.path.join(a.root, "labels", sp, f.rsplit(".", 1)[0] + ".txt")
            if os.path.exists(lab):
                for line in open(lab, encoding="utf-8"):
                    p = line.split()
                    if len(p) == 5 and p[0] == "1":
                        cx, cy, w, h = map(float, p[1:])
                        gts.append(((cx - w / 2) * W, (cy - h / 2) * H, (cx + w / 2) * W, (cy + h / 2) * H))
            methods = {}
            for name, r in (("v4", r4), ("v7", r7)):
                xy, cf = r.boxes.xyxy.tolist(), r.boxes.conf.tolist()
                kept = [xy[i] for i in nested_keep(xy, cf)]
                ok = [b for b in kept if not (b[0] <= EDGE * W or b[1] <= EDGE * H or b[2] >= (1 - EDGE) * W or b[3] >= (1 - EDGE) * H)]
                for rt in a.ratios:
                    methods[f"{name}+규칙 {rt}"] = [b for b in ok if b[3] > b[1] and (b[2] - b[0]) / (b[3] - b[1]) >= rt]
            methods["v7 fall 클래스"] = [b for b, c in zip(r7.boxes.xyxy.tolist(), r7.boxes.cls.tolist()) if int(c) == 1]
            groups = ["전체"] + [g for g in GROUPS if g.lower() in f.lower()]
            for mname, preds in methods.items():
                hit, tp = score(preds, gts)
                for g in groups:
                    s = acc[(sp, g, mname)]
                    s[0] += len(gts); s[1] += hit; s[2] += len(preds); s[3] += tp
            if (n + 1) % 500 == 0:
                print(sp, f"{n + 1}/{len(files)}", flush=True)
    rows = []
    for (sp, g, mname), (ng, hit, npred, tp) in sorted(acc.items()):
        rows.append([sp, g, mname, ng, npred, round(tp / npred, 3) if npred else "", round(hit / ng, 3) if ng else ""])
    with open(os.path.join(a.out, "rule_vs_class.csv"), "w", newline="", encoding="utf-8-sig") as fo:
        w = csv.writer(fo); w.writerow(["split", "지점", "방식", "정답 fall", "fall 판정 박스", "P", "R"]); w.writerows(rows)
    for r in rows:
        if r[1] == "전체":
            print(*r)
    print("결과:", os.path.join(a.out, "rule_vs_class.csv"))


if __name__ == "__main__":
    main()
