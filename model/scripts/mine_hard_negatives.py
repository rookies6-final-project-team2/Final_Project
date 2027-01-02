"""야간 train 중 학습에 안 쓴 프레임에서 v7 배경 오탐(하드 네거티브) 프레임을 찾는다 (WBS 4.9).

v7은 야간 train을 3장에 1장(night2c_train_every3.txt)만 썼다. 나머지 프레임에 v7을 conf 0.10으로 돌려
정답 박스 어느 것과도 IoU 0.3 미만인 예측 박스(배경 오탐)가 있는 프레임을 모은다. 평가셋(val · test)은 건드리지 않는다.
라벨은 그대로 쓴다(오탐 자리에는 정답이 없으니 배경으로 학습된다). 단, 라벨이 빠진 실제 사람일 수 있어 그림으로 확인한다.

  py -3.11 mine_hard_negatives.py --model <v7 best.pt> --images C:/night_ir_2class/images/train --used <night2c_train_every3.txt> --out <결과 폴더>
결과: <out>/fp_boxes.csv (이미지, 박스, conf, 클래스, 가장자리 여부), summary.txt, fp_sample_*.jpg (오탐 박스 확대, 빨강)
"""
import argparse, csv, os, random
from collections import Counter


def iou(p, q):
    w = max(0, min(p[2], q[2]) - max(p[0], q[0])); h = max(0, min(p[3], q[3]) - max(p[1], q[1]))
    i = w * h; u = (p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - i
    return i / u if u > 0 else 0


def main():
    from ultralytics import YOLO
    from PIL import Image, ImageDraw
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--images", required=True)
    ap.add_argument("--used", required=True, help="이미 학습에 쓴 이미지 목록 txt")
    ap.add_argument("--out", required=True)
    ap.add_argument("--conf", type=float, default=0.10)
    ap.add_argument("--iou", type=float, default=0.3)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--limit", type=int, default=0, help="시험용: 앞에서 N장만")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    used = {os.path.basename(l.strip().replace("\\", "/")) for l in open(a.used, encoding="utf-8") if l.strip()}
    files = sorted(f for f in os.listdir(a.images) if f.lower().endswith((".jpg", ".png")) and f not in used)
    if a.limit:
        files = files[:a.limit]
    print(f"안 쓴 프레임 {len(files)}장 (학습에 쓴 {len(used)}장 제외)", flush=True)
    labdir = a.images.replace("/images/", "/labels/").replace("\\images\\", "\\labels\\")
    model = YOLO(a.model)
    rows, n_img_fp, edge_cnt, done = [], 0, Counter(), 0
    for s in range(0, len(files), 256):
        chunk = [os.path.join(a.images, f) for f in files[s:s + 256]]
        for path, r in zip(chunk, model.predict(chunk, imgsz=960, conf=a.conf, batch=a.batch, verbose=False, stream=True)):
            H, W = r.orig_shape
            gts = []
            lab = os.path.join(labdir, os.path.basename(path).rsplit(".", 1)[0] + ".txt")
            if os.path.exists(lab):
                for line in open(lab, encoding="utf-8"):
                    p = line.split()
                    if len(p) == 5:
                        cx, cy, w, h = map(float, p[1:])
                        gts.append(((cx - w / 2) * W, (cy - h / 2) * H, (cx + w / 2) * W, (cy + h / 2) * H))
            fps = []
            for b, c, k in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist()):
                if all(iou(b, g) < a.iou for g in gts):
                    edge = b[0] <= 0.01 * W or b[1] <= 0.01 * H or b[2] >= 0.99 * W or b[3] >= 0.99 * H
                    fps.append([os.path.basename(path), *[round(v) for v in b], round(c, 3), int(k), int(edge)])
                    edge_cnt[int(edge)] += 1
            if fps:
                n_img_fp += 1; rows += fps
            done += 1
        print(f"{done}/{len(files)}  오탐 프레임 {n_img_fp}", flush=True)
    with open(os.path.join(a.out, "fp_boxes.csv"), "w", newline="", encoding="utf-8-sig") as fo:
        w = csv.writer(fo); w.writerow(["이미지", "x1", "y1", "x2", "y2", "conf", "클래스", "가장자리"]); w.writerows(rows)
    confs = sorted(r[5] for r in rows)
    band = Counter("0.10~0.20" if c < 0.2 else "0.20~0.40" if c < 0.4 else "0.40 이상" for c in confs)
    summ = [f"안 쓴 프레임 {len(files)}장 중 배경 오탐이 있는 프레임 {n_img_fp}장 ({n_img_fp / max(len(files), 1):.1%}), 오탐 박스 {len(rows)}개",
            f"가장자리에 닿은 박스 {edge_cnt[1]}, 안 닿은 박스 {edge_cnt[0]}",
            "conf 분포: " + ", ".join(f"{k} {band[k]}" for k in ("0.10~0.20", "0.20~0.40", "0.40 이상"))]
    open(os.path.join(a.out, "summary.txt"), "w", encoding="utf-8").write("\n".join(summ) + "\n")
    print("\n".join(summ))
    # 확인용 그림: conf 0.40 이상(라벨 누락 의심), 그 아래를 각각 48개
    random.seed(0)
    for tag, sel in (("high", [r for r in rows if r[5] >= 0.4]), ("low", [r for r in rows if r[5] < 0.4])):
        pick = random.sample(sel, min(48, len(sel)))
        if not pick:
            continue
        sheet = Image.new("RGB", (256 * 8, 256 * ((len(pick) + 7) // 8)))
        for j, r in enumerate(pick):
            im = Image.open(os.path.join(a.images, r[0])).convert("RGB")
            x1, y1, x2, y2 = r[1:5]
            ImageDraw.Draw(im).rectangle((x1, y1, x2, y2), outline=(255, 0, 0), width=3)
            m = max(x2 - x1, y2 - y1) * 1.5 + 40; cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
            t = im.crop((int(cx - m), int(cy - m), int(cx + m), int(cy + m))).resize((256, 256))
            ImageDraw.Draw(t).text((3, 3), f"{r[5]:.2f} {'E' if r[7] else ''}", fill=(255, 255, 0))
            sheet.paste(t, ((j % 8) * 256, (j // 8) * 256))
        sheet.save(os.path.join(a.out, f"fp_sample_{tag}.jpg"), quality=85)
    print("결과:", a.out)


if __name__ == "__main__":
    main()
