"""야간 사람 데이터 누운 모양 박스 검수 준비 (WBS 4.9, B안 2단계 전).

night_lying_stats.py의 wide_boxes.csv를 읽어 두 가지를 만든다. 원본 라벨은 바꾸지 않는다.
1) 가로/세로 1.3~1.6 박스(누운 사람·쪼그려 앉은 사람이 섞인 구간): 번호를 붙인 검수 그림
   review_band/sheet_###.jpg (한 장에 40개)와 번호표 review_band/index.csv
2) 1.6 이상 박스(fall로 바꿀 대상): v6로 다시 탐지해 정답 박스와 겹치는 예측이 없으면 '밀린 박스' 후보로 보고,
   근처의 비슷한 크기 예측을 고친 박스 후보로 적는다 → review_shift/suspects.csv, 그림 review_shift/sheet_###.jpg
   그림: 빨강 = 정답 박스, 파랑 = 고친 박스 후보, 노란 숫자 = 번호

  py -3.11 night_lying_review.py --root C:/night_ir_person --boxes <night_lying>/wide_boxes.csv --weights <v6 best.pt> --out <night_lying>
"""
import argparse
import csv
from pathlib import Path

EXTS = (".jpg", ".jpeg", ".png")


def find_image(root, split, stem):
    for e in EXTS:
        p = root / "images" / split / (stem + e)
        if p.exists():
            return p
    return None


def iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def to_xyxy(cx, cy, w, h, W, H):
    return ((cx - w / 2) * W, (cy - h / 2) * H, (cx + w / 2) * W, (cy + h / 2) * H)


def make_sheets(items, root, out_dir, draw, cols=5, rows=8, tw=300, th=190):
    import cv2
    import numpy as np
    per = cols * rows
    for s in range(0, len(items), per):
        chunk = items[s:s + per]
        sheet = np.zeros((th * rows, tw * cols, 3), np.uint8)
        for k, it in enumerate(chunk):
            ip = find_image(root, it["split"], it["file"])
            if ip is None:
                continue
            img = cv2.imdecode(np.fromfile(str(ip), dtype=np.uint8), cv2.IMREAD_COLOR)
            H, W = img.shape[:2]
            x1, y1, x2, y2 = draw(img, it, W, H)
            sz = int(max(x2 - x1, y2 - y1) * 1.6) + 60
            mx, my = int((x1 + x2) / 2), int((y1 + y2) / 2)
            crop = img[max(0, my - sz * 5 // 8):min(H, my + sz * 5 // 8), max(0, mx - sz):min(W, mx + sz)]
            crop = cv2.resize(crop, (tw, th))
            cv2.putText(crop, str(it["id"]), (4, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 255, 255), 2)
            sheet[(k // cols) * th:(k // cols + 1) * th, (k % cols) * tw:(k % cols + 1) * tw] = crop
        ok, buf = cv2.imencode(".jpg", sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if ok:
            buf.tofile(str(out_dir / f"sheet_{s // per + 1:03d}.jpg"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="C:/night_ir_person")
    ap.add_argument("--boxes", required=True, help="night_lying_stats.py의 wide_boxes.csv")
    ap.add_argument("--weights", required=True, help="v6 best.pt")
    ap.add_argument("--out", required=True)
    ap.add_argument("--band", default="1.3,1.6", help="검수할 애매한 구간")
    ap.add_argument("--fall-min", type=float, default=1.6, help="fall로 바꿀 가로/세로 최소값")
    ap.add_argument("--conf", type=float, default=0.25)
    ap.add_argument("--skip-shift", action="store_true", help="밀린 박스 찾기(탐지)를 건너뜀")
    a = ap.parse_args()

    import cv2

    root, out = Path(a.root), Path(a.out)
    lo, hi = (float(v) for v in a.band.split(","))
    with open(a.boxes, encoding="utf-8-sig") as f:
        boxes = list(csv.DictReader(f))

    # 1) 애매한 구간 검수 그림
    band_dir = out / "review_band"
    band_dir.mkdir(parents=True, exist_ok=True)
    band = [b for b in boxes if lo <= float(b["가로/세로"]) < hi]
    for i, b in enumerate(band, 1):
        b["id"] = i
    with open(band_dir / "index.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["번호", "split", "file", "box", "가로/세로", "cx", "cy", "w", "h", "판정"])
        for b in band:
            w.writerow([b["id"], b["split"], b["file"], b["box"], b["가로/세로"], b["cx"], b["cy"], b["w"], b["h"], ""])

    def draw_band(img, it, W, H):
        x1, y1, x2, y2 = to_xyxy(*(float(it[k]) for k in ("cx", "cy", "w", "h")), W, H)
        cv2.rectangle(img, (int(x1), int(y1)), (int(x2), int(y2)), (0, 0, 255), 2)
        return x1, y1, x2, y2

    make_sheets(band, root, band_dir, draw_band)
    print(f"애매한 구간 {lo}~{hi}: 박스 {len(band)}개 → {band_dir}", flush=True)
    if a.skip_shift:
        return

    # 2) 1.6 이상 박스 중 밀린 박스 후보
    from ultralytics import YOLO
    shift_dir = out / "review_shift"
    shift_dir.mkdir(parents=True, exist_ok=True)
    tgt = [b for b in boxes if float(b["가로/세로"]) >= a.fall_min]
    by_img = {}
    for b in tgt:
        by_img.setdefault((b["split"], b["file"]), []).append(b)
    paths = []
    for split, stem in by_img:
        p = find_image(root, split, stem)
        if p is not None:
            paths.append(p.as_posix())
    lst = shift_dir / "images.txt"
    lst.write_text("\n".join(paths) + "\n", encoding="utf-8")
    print(f"1.6 이상 박스 {len(tgt)}개, 이미지 {len(paths)}장 탐지 시작", flush=True)

    model = YOLO(a.weights)
    sus = []
    for n, r in enumerate(model.predict(str(lst), imgsz=960, conf=a.conf, batch=16, stream=True, verbose=False), 1):
        p = Path(r.path)
        split = p.parent.name
        H, W = r.orig_shape
        preds = r.boxes.xyxy.tolist()
        for b in by_img.get((split, p.stem), []):
            g = to_xyxy(*(float(b[k]) for k in ("cx", "cy", "w", "h")), W, H)
            if any(iou(g, q) >= 0.3 for q in preds):
                continue
            gw, gh = g[2] - g[0], g[3] - g[1]
            gcx, gcy = (g[0] + g[2]) / 2, (g[1] + g[3]) / 2
            best, bd = None, None
            for q in preds:
                qw, qh = q[2] - q[0], q[3] - q[1]
                ratio = (qw * qh) / max(gw * gh, 1e-6)
                d = ((q[0] + q[2]) / 2 - gcx) ** 2 + ((q[1] + q[3]) / 2 - gcy) ** 2
                if 0.4 <= ratio <= 2.5 and d ** 0.5 <= 3 * max(gw, gh) and (bd is None or d < bd):
                    best, bd = q, d
            sus.append({**b, "cand": best, "W": W, "H": H})
        if n % 2000 == 0:
            print(f"  {n}/{len(paths)}", flush=True)

    for i, s in enumerate(sus, 1):
        s["id"] = i
    with open(shift_dir / "suspects.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["번호", "split", "file", "box", "가로/세로", "cx", "cy", "w", "h",
                    "후보 cx", "후보 cy", "후보 w", "후보 h", "판정"])
        for s in sus:
            c = s["cand"]
            cand = ["", "", "", ""] if c is None else [
                f"{(c[0] + c[2]) / 2 / s['W']:.5f}", f"{(c[1] + c[3]) / 2 / s['H']:.5f}",
                f"{(c[2] - c[0]) / s['W']:.5f}", f"{(c[3] - c[1]) / s['H']:.5f}"]
            w.writerow([s["id"], s["split"], s["file"], s["box"], s["가로/세로"], s["cx"], s["cy"], s["w"], s["h"],
                        *cand, ""])

    def draw_shift(img, it, W, H):
        g = to_xyxy(*(float(it[k]) for k in ("cx", "cy", "w", "h")), W, H)
        cv2.rectangle(img, (int(g[0]), int(g[1])), (int(g[2]), int(g[3])), (0, 0, 255), 2)
        x1, y1, x2, y2 = g
        c = it["cand"]
        if c is not None:
            cv2.rectangle(img, (int(c[0]), int(c[1])), (int(c[2]), int(c[3])), (255, 128, 0), 2)
            x1, y1, x2, y2 = min(x1, c[0]), min(y1, c[1]), max(x2, c[2]), max(y2, c[3])
        return x1, y1, x2, y2

    make_sheets(sus, root, shift_dir, draw_shift)
    no_cand = sum(s["cand"] is None for s in sus)
    print(f"밀린 박스 후보 {len(sus)}개 (고친 박스 후보 없음 {no_cand}개) → {shift_dir}")


if __name__ == "__main__":
    main()
