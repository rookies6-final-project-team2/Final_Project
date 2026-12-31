"""야간 2클래스 라벨(make_night_2class.py 결과)로 v6를 평가한다 (WBS 4.9).

- v6: 2클래스(person·fall) 클래스별 P·R·mAP50·mAP50-95
- v4·v6: 클래스 무관(single_cls) 사람 탐지 — 누운 사람까지 포함한 '사람을 찾았는가'
결과는 --out/eval_night_2class.csv

  py -3.11 eval_night_2class.py --data C:/night_ir_2class/data.yaml --v4 <v4 best.pt> --v6 <v6 best.pt> --out <결과 폴더>
"""
import argparse
import csv
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="C:/night_ir_2class/data.yaml")
    ap.add_argument("--v4", required=True)
    ap.add_argument("--v6", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--splits", default="val,test")
    ap.add_argument("--label", default="v6", help="--v6 자리에 준 모델의 이름 (예: v7)")
    a = ap.parse_args()

    from ultralytics import YOLO

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for split in a.splits.split(","):
        m6 = YOLO(a.v6)
        r = m6.val(data=a.data, split=split, imgsz=960, batch=16, project=str(out), name=f"{a.label}_{split}_2class",
                   exist_ok=True, plots=True, verbose=False)
        for ci, cname in m6.names.items():
            if ci in r.box.ap_class_index:
                p, rc, ap50, ap95 = r.box.class_result(list(r.box.ap_class_index).index(ci))
                rows.append([a.label, split, cname, f"{p:.3f}", f"{rc:.3f}", f"{ap50:.3f}", f"{ap95:.3f}"])
                print(rows[-1], flush=True)
        for name, w in (("v4", a.v4), (a.label, a.v6)):
            r = YOLO(w).val(data=a.data, split=split, imgsz=960, batch=16, single_cls=True, project=str(out),
                            name=f"{name}_{split}_agnostic", exist_ok=True, plots=False, verbose=False)
            rows.append([name, split, "클래스 무관", f"{r.box.mp:.3f}", f"{r.box.mr:.3f}", f"{r.box.map50:.3f}",
                         f"{r.box.map:.3f}"])
            print(rows[-1], flush=True)
    with open(out / "eval_night_2class.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["모델", "split", "클래스", "P", "R", "mAP50", "mAP50-95"])
        w.writerows(rows)
    print(f"\n저장: {out / 'eval_night_2class.csv'}")


if __name__ == "__main__":
    main()
