"""평가 라벨 v2 사본을 만든다 (WBS 4.9). 원본 D:/Data/fall_2class 는 건드리지 않는다.

draft csv의 판정초안에 따라 fall(1) 박스를 person(0)으로 바꾼다.
  v2  : person, sit → person      (애매는 fall 유지, 기준안)
  v2b : person, sit, amb → person (애매까지 바꾼 민감도 확인용)
이미지는 하드링크(같은 드라이브, 용량 거의 0)로, 안 되면 복사한다.

  py -3.11 make_eval_v2.py --src D:/Data/fall_2class --draft D:/Data/fall_2class/review_eval_v2/draft_v1.csv
결과: D:/Data/fall_2class_eval_v2/, D:/Data/fall_2class_eval_v2b/ (각각 images·labels·data.yaml, changes.csv)
"""
import argparse, csv, os, shutil

ap = argparse.ArgumentParser()
ap.add_argument("--src", default="D:/Data/fall_2class")
ap.add_argument("--draft", required=True)
a = ap.parse_args()
draft = list(csv.DictReader(open(a.draft, encoding="utf-8-sig")))
VARIANTS = {"fall_2class_eval_v2": {"person", "sit"}, "fall_2class_eval_v2b": {"person", "sit", "amb"}}

for name, cats in VARIANTS.items():
    dst = os.path.join(os.path.dirname(a.src.rstrip("/\\")), name)
    change = {}
    for r in draft:
        if r["판정초안"] in cats:
            change.setdefault((r["split"], r["이미지"]), set()).add(int(r["줄"]))
    n_img = n_link = n_box = 0
    log = []
    for sp in ("val", "test"):
        si, sl = os.path.join(a.src, "images", sp), os.path.join(a.src, "labels", sp)
        di, dl = os.path.join(dst, "images", sp), os.path.join(dst, "labels", sp)
        os.makedirs(di, exist_ok=True); os.makedirs(dl, exist_ok=True)
        for f in os.listdir(si):
            t = os.path.join(di, f)
            if not os.path.exists(t):
                try:
                    os.link(os.path.join(si, f), t); n_link += 1
                except OSError:
                    shutil.copy2(os.path.join(si, f), t)
            n_img += 1
            lab = f.rsplit(".", 1)[0] + ".txt"
            src_lab = os.path.join(sl, lab)
            lines = open(src_lab, encoding="utf-8").read().splitlines() if os.path.exists(src_lab) else []
            for k in change.get((sp, f), ()):
                p = lines[k].split()
                assert p[0] == "1", (sp, f, k)
                lines[k] = " ".join(["0"] + p[1:]); n_box += 1
                log.append([sp, f, k])
            with open(os.path.join(dl, lab), "w", encoding="utf-8") as fo:
                fo.write("\n".join(lines) + ("\n" if lines else ""))
    with open(os.path.join(dst, "data.yaml"), "w", encoding="utf-8") as fo:
        fo.write(f"path: {dst.replace(os.sep, '/')}\ntrain: images/val\nval: images/val\ntest: images/test\nnc: 2\nnames: ['person', 'fall']\n")
    with open(os.path.join(dst, "changes.csv"), "w", newline="", encoding="utf-8-sig") as fo:
        w = csv.writer(fo); w.writerow(["split", "이미지", "줄"]); w.writerows(log)
    for c in ("val.cache", "test.cache"):
        p = os.path.join(dst, "labels", c)
        if os.path.exists(p):
            os.remove(p)
    print(f"{name}: 이미지 {n_img} (하드링크 {n_link}), fall→person {n_box}")
