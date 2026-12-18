"""
YOLO 데이터셋 이미지에서 사람 박스의 머리 부분을 블러 처리한 사본을 만든다.

배경: AI Hub 객체데이터·주간 CCTV·E02는 얼굴이 비식별화(블러)돼 있고, 사건사고데이터이미지는 블러가 없다.
v3가 블러에 의존한다는 가설을 확인하고(평가용 사본), 학습 때 블러 유무에 덜 의존하게 하려고(학습용 일부 블러) 쓴다.

머리 영역(근사): 박스 위쪽 22% 높이, 박스 가로 중심에서 좌우 2r (r = min(박스 너비, 머리 높이)/2, 최소 3px),
가우시안 블러 sigma = max(2, r). 얼굴 위치 라벨이 없어 박스 비율로 정한 근사다(누운 사람은 머리가 박스 위쪽이 아닐 수 있음).

--fraction 1.0 이면 모든 이미지, 0.5 이면 파일 이름 md5 기준으로 절반(재현 가능)을 블러한다.
블러하지 않는 이미지는 하드링크(같은 드라이브) 또는 복사. 라벨은 복사. 원본은 건드리지 않는다.

사용 예 (Git Bash, model/ 폴더에서)
  py -3.11 scripts/blur_heads.py --data C:/night_ir_event --out C:/night_ir_event_blur --splits val,test --fraction 1.0
  py -3.11 scripts/blur_heads.py --data C:/night_ir_event --out C:/night_ir_event_half --splits train --fraction 0.5
"""
import argparse
import hashlib
import os
import shutil
from concurrent.futures import ThreadPoolExecutor

HEAD_FRAC = 0.22


def head_blur(img, boxes):
    import cv2
    h, w = img.shape[:2]
    for cx, cy, bw, bh in boxes:
        x1, y1, x2, y2 = int((cx - bw / 2) * w), int((cy - bh / 2) * h), int((cx + bw / 2) * w), int((cy + bh / 2) * h)
        hh = max(4, int((y2 - y1) * HEAD_FRAC))
        r = max(3, min(x2 - x1, hh) // 2)
        c = (x1 + x2) // 2
        xa, xb, ya, yb = max(0, c - 2 * r), min(w, c + 2 * r), max(0, y1), min(h, y1 + hh)
        if xb > xa and yb > ya:
            img[ya:yb, xa:xb] = cv2.GaussianBlur(img[ya:yb, xa:xb], (0, 0), max(2, r))
    return img


def picked(name, fraction):
    if fraction >= 1:
        return True
    return int(hashlib.md5(name.encode("utf-8")).hexdigest()[:8], 16) / 0xFFFFFFFF < fraction


def main():
    import cv2
    import numpy as np
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--splits", default="train,val,test")
    ap.add_argument("--fraction", type=float, default=1.0)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    if os.path.abspath(a.out) == os.path.abspath(a.data):
        raise SystemExit("출력 폴더를 원본과 다르게 지정하세요.")
    sps = a.splits.split(",")
    for sp in sps:
        si, sl = os.path.join(a.data, "images", sp), os.path.join(a.data, "labels", sp)
        oi, ol = os.path.join(a.out, "images", sp), os.path.join(a.out, "labels", sp)
        os.makedirs(oi, exist_ok=True)
        os.makedirs(ol, exist_ok=True)
        files = sorted(f for f in os.listdir(si) if f.lower().endswith((".jpg", ".jpeg", ".png")))

        def one(f):
            st = os.path.splitext(f)[0]
            lab = os.path.join(sl, st + ".txt")
            boxes = []
            if os.path.exists(lab):
                shutil.copyfile(lab, os.path.join(ol, st + ".txt"))
                boxes = [tuple(map(float, l.split()[1:5])) for l in open(lab, encoding="utf-8") if len(l.split()) == 5]
            dst = os.path.join(oi, f)
            if os.path.exists(dst):
                return 0
            if boxes and picked(f, a.fraction):
                img = cv2.imdecode(np.fromfile(os.path.join(si, f), np.uint8), cv2.IMREAD_COLOR)
                ok, buf = cv2.imencode(".jpg", head_blur(img, boxes), [cv2.IMWRITE_JPEG_QUALITY, 95])
                buf.tofile(dst)
                return 1
            try:
                os.link(os.path.join(si, f), dst)
            except OSError:
                shutil.copy2(os.path.join(si, f), dst)
            return 0

        with ThreadPoolExecutor(a.workers) as ex:
            n = sum(ex.map(one, files, chunksize=64))
        print(f"{sp}: {len(files):,}장 중 블러 {n:,}장 → {oi}")
    with open(os.path.join(a.out, "data.yaml"), "w", encoding="utf-8") as f:
        f.write(f"path: {os.path.abspath(a.out).replace(os.sep, '/')}\n"
                + "".join(f"{k}: images/{k if k in sps else sps[0]}\n" for k in ("train", "val", "test"))
                + "nc: 1\nnames: ['person']\n")
    with open(os.path.join(a.out, "blur_info.txt"), "w", encoding="utf-8") as f:
        f.write(f"source={a.data}\nsplits={a.splits}\nfraction={a.fraction}\nhead_frac={HEAD_FRAC}\n")


if __name__ == "__main__":
    main()
