"""평가셋(val·test) fall 정답 중 쪼그림 등 경계 자세 후보를 뽑아 확대 그림을 만든다 (WBS 4.9, 평가 라벨 v2).

후보: fall 박스 중 픽셀 기준 세로/가로 >= --ratio (누운 자세는 가로로 길어 빠진다).
  candidates : python eval_relabel_candidates.py candidates --root D:/Data/fall_2class --out <폴더>
  sheets     : python eval_relabel_candidates.py sheets --out <폴더> [--start 0 --end 9999]
결과: <out>/candidates.csv (id, split, 이미지, 라벨 줄 번호, 박스, 비율), <out>/sheets/sheet_NNN.jpg (번호가 id)
"""
import argparse, csv, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument("cmd", choices=["candidates", "sheets"])
ap.add_argument("--root", default="D:/Data/fall_2class")
ap.add_argument("--out", required=True)
ap.add_argument("--ratio", type=float, default=0.75)
ap.add_argument("--start", type=int, default=0)
ap.add_argument("--end", type=int, default=10**9)
ap.add_argument("--per", type=int, default=30)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
CSV = os.path.join(a.out, "candidates.csv")


def local(p):  # 캐시의 Windows 경로를 이 PC 경로로
    p = p.replace("\\", "/")
    return os.path.join(a.root, p.split("/fall_2class/", 1)[1]) if "/fall_2class/" in p else p


if a.cmd == "candidates":
    rows = []
    for sp in ("val", "test"):
        c = np.load(os.path.join(a.root, "labels", f"{sp}.cache"), allow_pickle=True).item()
        for L in c["labels"]:
            H, W = L["shape"]
            lab = local(L["im_file"]).replace("/images/", "/labels/").rsplit(".", 1)[0] + ".txt"
            for k, line in enumerate(open(lab, encoding="utf-8")):
                p = line.split()
                if len(p) != 5 or p[0] != "1":
                    continue
                cx, cy, w, h = map(float, p[1:])
                r = (h * H) / (w * W) if w > 0 else 0
                if r >= a.ratio:
                    rows.append([sp, L["im_file"].replace("\\", "/").rsplit("/", 1)[-1], k,
                                 round((cx - w / 2) * W), round((cy - h / 2) * H), round((cx + w / 2) * W), round((cy + h / 2) * H), round(r, 2)])
    rows.sort(key=lambda r: (r[0], r[1]))
    with open(CSV, "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f); wr.writerow(["id", "split", "이미지", "줄", "x1", "y1", "x2", "y2", "세로/가로"])
        for i, r in enumerate(rows):
            wr.writerow([i, *r])
    print("후보", len(rows), CSV)
else:
    rows = [r for r in csv.DictReader(open(CSV, encoding="utf-8-sig")) if a.start <= int(r["id"]) < a.end]
    os.makedirs(os.path.join(a.out, "sheets"), exist_ok=True)
    TW, TH, COLS = 300, 300, 6
    try:
        font = ImageFont.truetype("arial.ttf", 22)
    except Exception:
        font = ImageFont.load_default()
    for s in range(0, len(rows), a.per):
        chunk = rows[s:s + a.per]
        sheet = Image.new("RGB", (TW * COLS, TH * ((len(chunk) + COLS - 1) // COLS)))
        for j, r in enumerate(chunk):
            im = Image.open(os.path.join(a.root, "images", r["split"], r["이미지"])).convert("RGB")
            x1, y1, x2, y2 = (int(r[k]) for k in ("x1", "y1", "x2", "y2"))
            ImageDraw.Draw(im).rectangle((x1, y1, x2, y2), outline=(0, 255, 0), width=3)
            m = max(x2 - x1, y2 - y1) * 0.9 + 30; cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
            t = im.crop((int(cx - m), int(cy - m), int(cx + m), int(cy + m))).resize((TW, TH))
            d = ImageDraw.Draw(t); d.rectangle((0, 0, 70, 26), fill=(0, 0, 0)); d.text((3, 1), r["id"], fill=(255, 255, 0), font=font)
            sheet.paste(t, ((j % COLS) * TW, (j // COLS) * TH))
        n = int(chunk[0]["id"]) // a.per
        sheet.save(os.path.join(a.out, "sheets", f"sheet_{n:03d}.jpg"), quality=82)
    print("그림", len(rows), "개")
