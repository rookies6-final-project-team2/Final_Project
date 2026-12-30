"""쓰러짐 2클래스 v6를 val·test의 출처·장소(그룹)별로 나눠 평가한다 (WBS 4.9, 검증·테스트 차이 확인).

meta.csv의 split·source·group으로 이미지 목록을 나눠 2클래스 val을 돌리고,
person·fall 각각의 P·R·mAP50·mAP50-95와 이미지·박스 수를 eval_by_group.csv로 저장한다.

  py -3.11 eval_fall_by_group.py --fall D:/Data/fall_2class --weights <v6 best.pt> --out <결과 폴더>
"""
import argparse
import csv
from collections import defaultdict
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fall", default="D:/Data/fall_2class")
    ap.add_argument("--weights", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--splits", default="val,test")
    a = ap.parse_args()

    from ultralytics import YOLO

    root = Path(a.fall)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    lists = out / "lists"
    lists.mkdir(exist_ok=True)

    groups = defaultdict(list)
    with open(root / "meta.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["split"] not in a.splits.split(","):
                continue
            p = (root / "images" / r["split"] / r["file"]).as_posix()
            groups[(r["split"], "전체", "전체")].append(p)
            groups[(r["split"], r["source"], "전체")].append(p)
            groups[(r["split"], r["source"], r["group"])].append(p)

    model = YOLO(a.weights)
    rows = []
    for (split, source, group), paths in sorted(groups.items()):
        tag = f"{split}_{source}_{group}".replace("전체", "all")
        lst = lists / f"{tag}.txt"
        lst.write_text("\n".join(paths) + "\n", encoding="utf-8")
        y = lists / f"{tag}.yaml"
        y.write_text(f"path: '{root.as_posix()}'\ntrain: '{lst.as_posix()}'\nval: '{lst.as_posix()}'\n"
                     "nc: 2\nnames: ['person', 'fall']\n", encoding="utf-8")
        m = model.val(data=str(y), split="val", imgsz=960, batch=16, project=str(out), name=f"run_{tag}",
                      exist_ok=True, plots=False, verbose=False)
        nt = getattr(m, "nt_per_class", None)
        for ci, cname in model.names.items():
            if ci in m.box.ap_class_index:
                p, r, ap50, ap = m.box.class_result(list(m.box.ap_class_index).index(ci))
            else:
                p = r = ap50 = ap = float("nan")
            n_box = int(nt[ci]) if nt is not None else ""
            rows.append([split, source, group, len(paths), cname, n_box,
                         f"{p:.3f}", f"{r:.3f}", f"{ap50:.3f}", f"{ap:.3f}"])
            print(rows[-1], flush=True)

    with open(out / "eval_by_group.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["분할", "출처", "그룹", "이미지", "클래스", "박스", "P", "R", "mAP50", "mAP50-95"])
        w.writerows(rows)
    print(f"\n저장: {out / 'eval_by_group.csv'}")


if __name__ == "__main__":
    main()
