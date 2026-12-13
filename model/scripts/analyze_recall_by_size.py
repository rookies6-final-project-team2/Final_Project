"""
야간 IR 사람 탐지 모델 - 놓친 사람 분석 (test split)

무엇을 보나
  1) 박스 크기(원본 픽셀 높이)별 Recall  → 작은 사람을 주로 놓치는지 (imgsz 960 근거)
  2) 자세(서 있음 / 누워 있음: 가로 > 세로)별 Recall
  3) 카메라(지점)별 Recall              → 특정 장소에 몰려 있는지
  4) conf 임계값별 전체 Recall·오탐 수  → 임계값을 낮추면 얼마나 회복되는지
  5) --meta (convert_night_ir_event.py 의 meta.csv) 를 주면 지점·종류·이벤트별,
     순수 쓰러짐 이벤트(사람 1명) 프레임의 지점별 Recall도 함께 본다
  각 표는 conf 임계값 여러 개(0.001, 0.1, 0.25, 0.5)로 함께 계산한다.

출력 (--out 폴더)
  summary.txt            위 표 전체
  missed_gt.csv          conf 0.25에서 놓친 사람 목록 (이미지, 박스, 크기)
  missed_vis/*.jpg       놓친 사람이 많은 이미지 일부를 그려서 저장 (빨강: 놓침, 초록: 맞춤, 노랑: 예측)
  preds.json             예측 결과 캐시 (다시 돌릴 때 --reuse-preds 로 추론 생략)

사용 예 (PowerShell)
  python analyze_recall_by_size.py --model runs/detect/night_ir_v1/weights/best.pt --data C:\\night_ir_person --out C:\\night_ir_person\\analysis_v1
"""
import argparse
import csv
import json
import os
from collections import defaultdict

IOU_TH = 0.5
CONF_THS = [0.001, 0.1, 0.25, 0.5]
H_BINS = [(0, 40, "<40px"), (40, 80, "40-80px"), (80, 160, "80-160px"), (160, 1e9, ">=160px")]


def iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def load_gt(label_path, w, h, dup_iou=0.0):
    boxes = []
    if os.path.exists(label_path):
        for line in open(label_path, encoding="utf-8"):
            p = line.split()
            if len(p) != 5:
                continue
            cx, cy, bw, bh = (float(v) for v in p[1:])
            boxes.append([(cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h])
    # 중복 박스 제거 (학습 때 Ultralytics가 지운 것과 같게)
    uniq = []
    for b in boxes:
        if not any(max(abs(b[i] - u[i]) for i in range(4)) < 1e-3 for u in uniq):
            uniq.append(b)
    # 거의 같은 박스(같은 사람을 조금 어긋나게 두 번 라벨) 병합: IoU >= dup_iou 이면 하나만 남김
    if dup_iou > 0:
        kept = []
        for b in sorted(uniq, key=lambda x: -(x[2] - x[0]) * (x[3] - x[1])):
            if not any(iou(b, k) >= dup_iou for k in kept):
                kept.append(b)
        return kept, len(uniq) - len(kept)
    return uniq, 0


def match(gts, preds, conf_th):
    """conf 높은 예측부터 IoU가 가장 큰 미매칭 GT에 매칭. 반환: GT별 매칭 여부, 오탐 수"""
    ps = sorted([p for p in preds if p[4] >= conf_th], key=lambda p: -p[4])
    hit = [False] * len(gts)
    fp = 0
    for p in ps:
        best, bi = IOU_TH, -1
        for i, g in enumerate(gts):
            if not hit[i]:
                v = iou(p, g)
                if v >= best:
                    best, bi = v, i
        if bi >= 0:
            hit[bi] = True
        else:
            fp += 1
    return hit, fp


def camera_of(name):
    # 객체데이터이미지_IR_P07098_3_20210813_21_001_00014
    t = name.split("_")
    try:
        i = t.index("IR")
        return f"{t[i + 1]}_{t[i + 2]}"
    except (ValueError, IndexError):
        return "?"


def h_bin(px):
    for lo, hi, name in H_BINS:
        if lo <= px < hi:
            return name
    return H_BINS[-1][2]


def run_predict(model_path, img_dir, imgsz, batch):
    from ultralytics import YOLO
    model = YOLO(model_path)
    files = sorted(f for f in os.listdir(img_dir) if f.lower().endswith((".jpg", ".jpeg", ".png")))
    out = {}
    for i in range(0, len(files), 512):
        chunk = [os.path.join(img_dir, f) for f in files[i:i + 512]]
        for r in model.predict(chunk, imgsz=imgsz, conf=0.001, batch=batch, stream=True, verbose=False):
            h, w = r.orig_shape
            b = r.boxes
            out[os.path.basename(r.path)] = {
                "w": w, "h": h,
                "p": [[*map(float, xy), float(c)] for xy, c in zip(b.xyxy.tolist(), b.conf.tolist())],
            }
        print(f"  추론 {min(i + 512, len(files)):,}/{len(files):,}")
    return out


def table(title, keys, stats):
    lines = [f"\n== {title} ==", "구분".ljust(14) + "사람 수".rjust(9) + "".join(f"  R@{c:<5}" for c in CONF_THS)]
    for k in keys:
        n = stats[(k, CONF_THS[0])][1]
        if n == 0:
            continue
        lines.append(f"{k:<14}{n:>9,}" + "".join(f"  {stats[(k, c)][0] / n:>7.3f}" for c in CONF_THS))
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True, help="변환 데이터셋 루트 (images/, labels/ 가 있는 곳)")
    ap.add_argument("--split", default="test")
    ap.add_argument("--out", required=True)
    ap.add_argument("--imgsz", type=int, default=960)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--reuse-preds", action="store_true")
    ap.add_argument("--ul-json", default="",
                    help="Ultralytics 'yolo val ... save_json=True' 가 만든 predictions.json 을 예측으로 사용 (val 과 같은 전처리)")
    ap.add_argument("--meta", default="", help="meta.csv (file, site, kind, event 열). 주면 그룹별 Recall 추가")
    ap.add_argument("--vis", type=int, default=40, help="그림으로 저장할 이미지 수")
    ap.add_argument("--confs", default="0.001,0.1,0.25,0.5",
                    help="표에 쓸 conf 임계값 목록. 'f1' 을 넣으면 F1이 가장 높은 conf를 자동으로 찾아 추가 (예: f1,0.05,0.1,0.25)")
    ap.add_argument("--dup-iou", type=float, default=0.0,
                    help="0보다 크면 IoU가 이 값 이상인 정답 박스 쌍을 같은 사람으로 보고 하나로 합쳐서 평가 (예: 0.6)")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    global CONF_THS
    want_f1 = "f1" in [c.strip().lower() for c in args.confs.split(",")]
    CONF_THS = sorted({float(c) for c in args.confs.split(",") if c.strip().lower() != "f1"})
    img_dir = os.path.join(args.data, "images", args.split)
    lab_dir = os.path.join(args.data, "labels", args.split)
    cache = os.path.join(args.out, "preds.json")
    meta = {}
    if args.meta:
        with open(args.meta, encoding="utf-8-sig") as f:
            meta = {r["file"]: r for r in csv.DictReader(f) if r.get("split", args.split) == args.split}

    if args.ul_json:
        from PIL import Image
        raw = json.load(open(args.ul_json, encoding="utf-8"))
        by = defaultdict(list)
        for r in raw:
            x, y, w_, h_ = r["bbox"]
            by[str(r["image_id"])].append([x, y, x + w_, y + h_, float(r["score"])])
        preds = {}
        for f in sorted(os.listdir(img_dir)):
            if not f.lower().endswith((".jpg", ".jpeg", ".png")):
                continue
            with Image.open(os.path.join(img_dir, f)) as im:
                w, h = im.size
            preds[f] = {"w": w, "h": h, "p": by.get(os.path.splitext(f)[0], [])}
        print(f"Ultralytics 예측 사용: 이미지 {len(preds):,}장, 예측 {len(raw):,}개")
    elif args.reuse_preds and os.path.exists(cache):
        preds = json.load(open(cache, encoding="utf-8"))
        print(f"예측 캐시 사용: {len(preds):,}장")
    else:
        preds = run_predict(args.model, img_dir, args.imgsz, args.batch)
        json.dump(preds, open(cache, "w", encoding="utf-8"))

    f1_line = None
    if want_f1:
        grid = [round(0.01 * i, 2) for i in range(1, 61)]
        tp, fpn, ngt = defaultdict(int), defaultdict(int), 0
        for name, d in preds.items():
            gts, _ = load_gt(os.path.join(lab_dir, os.path.splitext(name)[0] + ".txt"), d["w"], d["h"], args.dup_iou)
            ngt += len(gts)
            for c in grid:
                hit, fp = match(gts, d["p"], c)
                tp[c] += sum(hit)
                fpn[c] += fp
        best = max(grid, key=lambda c: 2 * tp[c] / max(2 * tp[c] + fpn[c] + (ngt - tp[c]), 1))
        P = tp[best] / max(tp[best] + fpn[best], 1)
        R = tp[best] / max(ngt, 1)
        f1_line = f"F1 최대 conf = {best} (P {P:.3f}, R {R:.3f}, F1 {2 * P * R / max(P + R, 1e-9):.3f})"
        print(f1_line)
        CONF_THS = sorted(set(CONF_THS) | {best})

    # stats[(그룹, conf)] = [맞춘 수, 전체 수]
    st = defaultdict(lambda: [0, 0])
    fp_total = defaultdict(int)
    missed_rows, per_img_missed = [], []
    n_img = 0
    dup_total = dup_imgs = 0
    # 정답 박스끼리 많이 겹치는 쌍(라벨 중복 의심) 집계 - dup_iou 와 무관하게 항상 계산
    near_pairs = defaultdict(int)
    for name, d in preds.items():
        g, _ = load_gt(os.path.join(lab_dir, os.path.splitext(name)[0] + ".txt"), d["w"], d["h"])
        for i in range(len(g)):
            for j in range(i + 1, len(g)):
                v = iou(g[i], g[j])
                for th in (0.5, 0.6, 0.7, 0.8):
                    if v >= th:
                        near_pairs[th] += 1
    for name, d in preds.items():
        w, h = d["w"], d["h"]
        gts, ndup = load_gt(os.path.join(lab_dir, os.path.splitext(name)[0] + ".txt"), w, h, args.dup_iou)
        dup_total += ndup
        if ndup:
            dup_imgs += 1
        n_img += 1
        cam = camera_of(name)
        for c in CONF_THS:
            hit, fp = match(gts, d["p"], c)
            fp_total[c] += fp
            for g, ok in zip(gts, hit):
                bh, bw = g[3] - g[1], g[2] - g[0]
                keys = ["전체", h_bin(bh), "누움(w>h)" if bw > bh else "서있음", "cam:" + cam]
                m = meta.get(name)
                if m:
                    keys += ["site:" + m["site"], "kind:" + m["kind"], "event:" + m["event"]]
                    if m["kind"] == "fall":
                        keys += ["fall:" + m["site"], "fallpose:" + ("누움(w>=1.2h)" if bw >= 1.2 * bh else "그 밖")]
                        if m["event"] == "쓰러짐":
                            keys += ["pure:" + m["site"], "pure:전체"]
                for key in keys:
                    st[(key, c)][1] += 1
                    st[(key, c)][0] += int(ok)
            if c == (0.25 if 0.25 in CONF_THS else CONF_THS[len(CONF_THS) // 2]):
                miss = [g for g, ok in zip(gts, hit) if not ok]
                for g in miss:
                    missed_rows.append([name, cam, *[round(v, 1) for v in g], round(g[3] - g[1], 1), round(g[2] - g[0], 1)])
                if miss:
                    per_img_missed.append((len(miss), name, gts, hit))

    imgsz_txt = "Ultralytics val 예측(--ul-json) 설정을 따름" if args.ul_json else str(args.imgsz)
    lines = [f"모델: {args.model}", f"split: {args.split}, 이미지 {n_img:,}장, imgsz {imgsz_txt}, IoU {IOU_TH}",
             "R@c = conf c 이상 예측만 쓸 때의 Recall",
             *( [f1_line, "모델끼리 비교할 때는 같은 conf보다 각 모델의 F1 최대 conf(운영점)에서 비교하는 게 공정함"] if f1_line else []),
             "",
             "== 정답 박스끼리 겹치는 쌍 (같은 사람 중복 라벨 의심) ==",
             *[f"IoU >= {th}: {near_pairs[th]:,}쌍" for th in (0.5, 0.6, 0.7, 0.8)],
             (f"→ --dup-iou {args.dup_iou} 적용: {dup_total:,}개 박스를 합침 ({dup_imgs:,}장)" if args.dup_iou > 0
              else "→ 지금은 합치지 않고 평가함 (--dup-iou 0.6 등으로 다시 돌려 비교)")]
    lines += table("전체", ["전체"], st)
    lines += table("사람 키(원본 픽셀 높이)별", [b[2] for b in H_BINS], st)
    lines += table("자세별", ["서있음", "누움(w>h)"], st)
    cams = sorted({k[0] for k in st if k[0].startswith("cam:")})
    lines += table("카메라별", cams, st)
    lines.append("카메라 평균(카메라마다 같은 가중치): " + "  ".join(
        f"R@{c}={sum(st[(k, c)][0] / st[(k, c)][1] for k in cams if st[(k, c)][1]) / max(len(cams), 1):.3f}" for c in CONF_THS))
    if meta:
        for title, pre in (("순수 쓰러짐 이벤트(사람 1명) 프레임, 지점별", "pure:"), ("쓰러짐 프레임 전체, 지점별", "fall:"),
                           ("쓰러짐 프레임 자세별", "fallpose:"), ("지점별 (모든 프레임)", "site:"),
                           ("종류별 (fall·prepost·other)", "kind:"), ("이벤트별 (모든 프레임)", "event:")):
            lines += table(title, sorted({k[0] for k in st if k[0].startswith(pre)}), st)
    lines.append("\n== conf별 오탐(매칭 안 된 예측) 수와 전체 P·R ==")
    for c in CONF_THS:
        tp_c, n_c = st[("전체", c)]
        lines.append(f"conf {c:<5}: 오탐 {fp_total[c]:,}개 (이미지당 {fp_total[c] / max(n_img, 1):.2f}), "
                     f"P {tp_c / max(tp_c + fp_total[c], 1):.3f}, R {tp_c / max(n_c, 1):.3f}")
    # 놓친 사람 중 작은 사람 비율
    tot_miss = sum(1 for _ in missed_rows)
    small_miss = sum(1 for r in missed_rows if r[6] < 80)
    if tot_miss:
        lines.append(f"\nconf {0.25 if 0.25 in CONF_THS else CONF_THS[len(CONF_THS) // 2]}에서 놓친 사람 {tot_miss:,}명 중 키 80px 미만: {small_miss:,}명 ({small_miss / tot_miss:.1%})")
    text = "\n".join(lines)
    print(text)
    open(os.path.join(args.out, "summary.txt"), "w", encoding="utf-8").write(text + "\n")

    with open(os.path.join(args.out, "missed_gt.csv"), "w", encoding="utf-8-sig", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["image", "camera", "x1", "y1", "x2", "y2", "height_px", "width_px"])
        wr.writerows(missed_rows)

    if args.vis > 0 and per_img_missed:
        import cv2
        import numpy as np
        vdir = os.path.join(args.out, "missed_vis")
        os.makedirs(vdir, exist_ok=True)
        per_img_missed.sort(key=lambda x: -x[0])
        for _, name, gts, hit in per_img_missed[:args.vis]:
            img = cv2.imdecode(np.fromfile(os.path.join(img_dir, name), np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                continue
            # 순서: 놓친 정답(빨강, 굵게) → 맞춘 정답(초록) → 예측(노랑, 얇게, conf 표시). 겹쳐도 다 보이게
            for g, ok in zip(gts, hit):
                if not ok:
                    cv2.rectangle(img, (int(g[0]) - 2, int(g[1]) - 2), (int(g[2]) + 2, int(g[3]) + 2), (0, 0, 255), 2)
            for g, ok in zip(gts, hit):
                if ok:
                    cv2.rectangle(img, (int(g[0]), int(g[1])), (int(g[2]), int(g[3])), (0, 200, 0), 2)
            for p in preds[name]["p"]:
                if p[4] >= 0.1:
                    cv2.rectangle(img, (int(p[0]) + 1, int(p[1]) + 1), (int(p[2]) - 1, int(p[3]) - 1), (0, 255, 255), 1)
                    cv2.putText(img, f"{p[4]:.2f}", (int(p[0]), int(p[3]) + 12), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 255, 255), 1)
            ok_, buf = cv2.imencode(".jpg", img)
            if ok_:
                buf.tofile(os.path.join(vdir, name))  # 한글 경로 저장
        print(f"놓친 사람이 많은 이미지 {min(args.vis, len(per_img_missed))}장 → {vdir}")
    print(f"\n결과: {args.out}")


if __name__ == "__main__":
    main()
