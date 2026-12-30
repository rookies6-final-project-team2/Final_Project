"""야간·주간 사람 데이터에서 v6가 'fall'로 예측한 박스 확인 (WBS 4.9).

이 데이터에는 fall 라벨이 없으므로 fall 예측은 전부 오탐으로 계산된다.
실제로 누워 있는 사람(라벨 문제)인지, 서 있거나 앉은 사람을 fall로 본 것(모델 문제)인지 눈으로 구분하려고
fall 박스를 모두 fall_boxes.csv에 적고, 신뢰도 높은 순으로 상위 N장을 그림으로 저장한다.
그림: 빨강 = fall 예측(신뢰도), 초록 = 정답 person 박스.

  py -3.11 check_fall_fp.py --weights <v6 best.pt> --out <결과 폴더>
"""
import argparse
import csv
from collections import Counter
from pathlib import Path

SETS = {
    "night": Path("C:/night_ir_person"),
    "day": Path("C:/Object Detection/Data/day_cctv"),
}
EXTS = {".jpg", ".jpeg", ".png", ".bmp"}
BINS = [0.10, 0.25, 0.40, 0.55, 0.70]


def read_gt(label_path, w, h):
    boxes = []
    if label_path.exists():
        for line in label_path.read_text(encoding="utf-8").split("\n"):
            p = line.split()
            if len(p) >= 5:
                cx, cy, bw, bh = (float(v) for v in p[1:5])
                boxes.append(((cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h))
    return boxes


def iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--splits", default="val,test")
    ap.add_argument("--conf", type=float, default=0.10, help="엔진 운영값과 같게 0.10")
    ap.add_argument("--top", type=int, default=60, help="그림으로 저장할 fall 박스 수(데이터별)")
    ap.add_argument("--night", default=str(SETS["night"]))
    ap.add_argument("--day", default=str(SETS["day"]))
    ap.add_argument("--sets", default="night,day", help="돌릴 데이터 (night,day)")
    a = ap.parse_args()

    import cv2
    from ultralytics import YOLO

    sets = {k: v for k, v in {"night": Path(a.night), "day": Path(a.day)}.items() if k in a.sets.split(",")}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    model = YOLO(a.weights)
    fall_id = [k for k, v in model.names.items() if v == "fall"][0]

    rows, n_images, n_imgs_with_fall = [], Counter(), Counter()
    for sname, root in sets.items():
        for split in a.splits.split(","):
            img_dir = root / "images" / split
            if not img_dir.exists():
                print(f"건너뜀(없음): {img_dir}")
                continue
            files = sorted(p for p in img_dir.iterdir() if p.suffix.lower() in EXTS)
            key = f"{sname}_{split}"
            n_images[key] = len(files)
            print(f"{key}: {len(files)}장", flush=True)
            # 경로 목록(list)을 넘기면 Ultralytics가 이미지를 모두 메모리에 올려 MemoryError가 난다.
            # txt 파일로 넘기면 한 배치씩 읽는다.
            lst = out / f"list_{key}.txt"
            lst.write_text("\n".join(p.as_posix() for p in files) + "\n", encoding="utf-8")

            def results():
                for i, r in enumerate(model.predict(str(lst), imgsz=960, conf=a.conf, batch=16, stream=True,
                                                    verbose=False), 1):
                    if i % 2000 == 0:
                        print(f"  {i}/{len(files)}", flush=True)
                    yield r

            for r in results():
                h, w = r.orig_shape
                src = Path(r.path)
                gt = read_gt(root / "labels" / split / (src.stem + ".txt"), w, h)
                found = False
                for b, c, cl in zip(r.boxes.xyxy.tolist(), r.boxes.conf.tolist(), r.boxes.cls.tolist()):
                    if int(cl) != fall_id:
                        continue
                    found = True
                    best = max((iou(b, g) for g in gt), default=0.0)
                    bw, bh = b[2] - b[0], b[3] - b[1]
                    rows.append([key, src.as_posix(), f"{c:.3f}", f"{best:.2f}", f"{bw / max(bh, 1e-6):.2f}",
                                 *(f"{v:.0f}" for v in b)])
                if found:
                    n_imgs_with_fall[key] += 1

    with open(out / "fall_boxes.csv", "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow(["데이터", "이미지", "conf", "정답 person과 IoU", "가로/세로", "x1", "y1", "x2", "y2"])
        wr.writerows(rows)

    lines = ["데이터, 이미지 수, fall 박스가 있는 이미지, fall 박스 수(conf 이상): " + ", ".join(f"{t:.2f}" for t in BINS)]
    for key in n_images:
        confs = [float(r[2]) for r in rows if r[0] == key]
        counts = ", ".join(str(sum(c >= t for c in confs)) for t in BINS)
        lines.append(f"{key}, {n_images[key]}, {n_imgs_with_fall[key]}, {counts}")
    lines.append("가로/세로 > 1 이면 누운 모양, 정답 person과 IoU >= 0.5 이면 라벨된 사람 위에 뜬 fall 박스")
    (out / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))

    shots = out / "top"
    shots.mkdir(exist_ok=True)
    for key in n_images:
        top = sorted((r for r in rows if r[0] == key), key=lambda r: -float(r[2]))[: a.top]
        for i, r in enumerate(top, 1):
            img = cv2.imdecode(__import__("numpy").fromfile(r[1], dtype="uint8"), cv2.IMREAD_COLOR)
            if img is None:
                continue
            h, w = img.shape[:2]
            sname, split = key.split("_")
            for g in read_gt(sets[sname] / "labels" / split / (Path(r[1]).stem + ".txt"), w, h):
                cv2.rectangle(img, (int(g[0]), int(g[1])), (int(g[2]), int(g[3])), (0, 200, 0), 2)
            x1, y1, x2, y2 = (int(float(v)) for v in r[5:9])
            cv2.rectangle(img, (x1, y1), (x2, y2), (0, 0, 255), 3)
            cv2.putText(img, f"fall {r[2]}", (x1, max(20, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
            ok, buf = cv2.imencode(".jpg", img)
            if ok:
                buf.tofile(str(shots / f"{key}_{i:03d}_{r[2]}.jpg"))
    print(f"\n저장: {out / 'summary.txt'}, {out / 'fall_boxes.csv'}, {shots}")


if __name__ == "__main__":
    main()
