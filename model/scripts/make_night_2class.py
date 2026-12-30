"""야간 사람 데이터(night_ir_person)를 2클래스(0 person, 1 fall) 라벨로 만든다 (WBS 4.9, B안 2단계).

원본은 바꾸지 않는다. 새 폴더(--out, 기본 C:/night_ir_2class)에
  labels/<split>/*.txt   2클래스 라벨
  images                 원본 images 폴더로 가는 디렉터리 정션(복사하지 않음)
  lists/<split>.txt      학습·평가용 이미지 목록(제외 이미지 빠짐, 경로는 --out/images/... 로 적음)
  excluded.csv, report.txt
를 만든다.

규칙 (정답 person 박스의 가로/세로, 픽셀 기준)
  - 가장자리에 닿거나(잘린 사람) 가로 40px 미만인 박스: person 유지
  - 밀린 박스 검수(shift_clips.csv)에 든 박스: fall → fall / replace → 후보 박스 위치로 옮겨 fall / exclude → 이미지 제외
  - 1.6 이상: fall
  - 1.3~1.6: 클립 검수(band_clips.csv) 판정대로 fall / person / exclude(이미지 제외)
  - 그 밖: person
  ※ 검수는 클립(영상) 단위 대표 프레임으로 했다(2026-12-29).

  py -3.11 make_night_2class.py --root C:/night_ir_person --review <night_lying 폴더> --out C:/night_ir_2class
"""
import argparse
import csv
import os
import re
import subprocess
from collections import Counter
from pathlib import Path

W_PX, H_PX = 1920, 1080
FALL_MIN, BAND_MIN = 1.6, 1.3
EXTS = (".jpg", ".jpeg", ".png")


def clip_of(stem):
    return re.sub(r"_\d+$", "", stem)


def is_edge(cx, cy, w, h):
    return cy + h / 2 >= 0.985 or cx - w / 2 <= 0.005 or cx + w / 2 >= 0.995 or cy - h / 2 <= 0.005


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="C:/night_ir_person")
    ap.add_argument("--review", required=True, help="night_lying 폴더 (review_shift/suspects.csv, review_clip/*.csv)")
    ap.add_argument("--out", default="C:/night_ir_2class")
    ap.add_argument("--splits", default="train,val,test")
    a = ap.parse_args()

    root, rev, out = Path(a.root), Path(a.review), Path(a.out)
    if (out / "labels").exists() and any((out / "labels").iterdir()):
        raise SystemExit(f"이미 있음: {out / 'labels'} (지우고 다시 실행)")

    # 클립 판정
    band = {}
    with open(rev / "review_clip" / "band_clips.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            band[(r["split"], r["clip"])] = r["판정"]
    shift_group = {}
    with open(rev / "review_clip" / "shift_clips.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            shift_group[(r["split"], r["clip"], r["후보 있음"] == "True")] = r["판정"]
    shift = {}  # (split, file, box) -> (판정, 후보 박스)
    with open(rev / "review_shift" / "suspects.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            has = bool(r["후보 cx"])
            d = shift_group.get((r["split"], clip_of(r["file"]), has))
            if d is None:  # 가장자리·작은 박스라 검수 대상에서 뺀 것
                continue
            cand = tuple(float(r[k]) for k in ("후보 cx", "후보 cy", "후보 w", "후보 h")) if has else None
            shift[(r["split"], r["file"], int(r["box"]))] = (d, cand)

    st = Counter()
    excluded = []
    (out / "lists").mkdir(parents=True, exist_ok=True)
    for split in a.splits.split(","):
        src = root / "labels" / split
        dst = out / "labels" / split
        dst.mkdir(parents=True, exist_ok=True)
        keep = []
        for lf in sorted(src.glob("*.txt")):
            stem = lf.stem
            lines, drop, why = [], False, ""
            for j, line in enumerate(lf.read_text(encoding="utf-8").split("\n")):
                p = line.split()
                if len(p) < 5:
                    continue
                cx, cy, w, h = (float(v) for v in p[1:5])
                cls = 0
                ratio = w * W_PX / (h * H_PX) if h > 0 else 0
                if is_edge(cx, cy, w, h) or w * W_PX < 40:
                    st[f"{split} person(가장자리·작음)"] += ratio >= BAND_MIN
                elif (split, stem, j) in shift:
                    d, cand = shift[(split, stem, j)]
                    if d == "exclude":
                        drop, why = True, "밀린 박스 검수 제외"
                    elif d == "replace" and cand:
                        cx, cy, w, h = cand
                        cls = 1
                        st[f"{split} fall(박스 교체)"] += 1
                    else:
                        cls = 1
                        st[f"{split} fall"] += 1
                elif ratio >= FALL_MIN:
                    cls = 1
                    st[f"{split} fall"] += 1
                elif ratio >= BAND_MIN:
                    d = band.get((split, clip_of(stem)), "exclude")
                    if d == "fall":
                        cls = 1
                        st[f"{split} fall(1.3~1.6 검수)"] += 1
                    elif d == "exclude":
                        drop, why = True, "1.3~1.6 검수 제외"
                lines.append(f"{cls} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
            if drop:
                excluded.append([split, stem, why])
                st[f"{split} 제외 이미지"] += 1
                continue
            (dst / lf.name).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
            img = next((e for e in EXTS if (root / "images" / split / (stem + e)).exists()), ".jpg")
            keep.append(f"{out.as_posix()}/images/{split}/{stem}{img}")
            st[f"{split} 이미지"] += 1
        (out / "lists" / f"{split}.txt").write_text("\n".join(keep) + "\n", encoding="utf-8")
        print(f"{split}: 이미지 {len(keep)}장", flush=True)

    with open(out / "excluded.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["split", "file", "이유"])
        w.writerows(excluded)

    # 이미지는 정션으로 연결한다. 목록 txt에 적은 경로(--out/images/...)를 Ultralytics가 그대로 써서
    # 라벨을 --out/labels 에서 찾는다(데이터 루트를 resolve 하지 않도록 yaml에는 목록 txt만 준다).
    link = out / "images"
    if not link.exists():
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(root / "images")], check=True)

    rep = "\n".join(f"{k}: {v}" for k, v in sorted(st.items()))
    (out / "report.txt").write_text(rep + "\n", encoding="utf-8")
    (out / "data.yaml").write_text(
        f"train: {out.as_posix()}/lists/train.txt\nval: {out.as_posix()}/lists/val.txt\n"
        f"test: {out.as_posix()}/lists/test.txt\nnc: 2\nnames: ['person', 'fall']\n", encoding="utf-8")
    print(rep)
    print(f"\n저장: {out}")


if __name__ == "__main__":
    main()
