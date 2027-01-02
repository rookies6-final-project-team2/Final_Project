"""
v7와 하드 네거티브 학습본(v8hn)을 같은 평가셋에서 비교한다. 예측은 conf 0.10(운영값) 이상만 쓰고,
P · R은 ultralytics val 기본값대로 F1이 가장 큰 임계값에서의 값이다(mAP50은 임계값과 무관).
  사람 탐지: 야간 IR test, 주간 test (person/fall 구분 없이 사람으로 봄, single_cls)
  쓰러짐: fall_2class_eval_v2 test (2클래스, 검수한 라벨)
실행: py -3.11 compare_hn.py --a <v7 best.pt> --b <v8hn best.pt>
"""
import argparse, csv, os
from ultralytics import YOLO

SETS = [
    ("야간 IR test", "D:/Data/fall_2class/eval1_night.yaml", True),
    ("주간 test", "D:/Data/fall_2class/eval1_day.yaml", True),
    ("쓰러짐 test(v2 라벨)", "D:/Data/fall_2class_eval_v2/data.yaml", False),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True); ap.add_argument("--b", required=True)
    ap.add_argument("--out", default="compare_hn.csv")
    a = ap.parse_args()
    rows = []
    for tag, w in (("v7", a.a), ("v8hn", a.b)):
        m = YOLO(w)
        for name, y, sc in SETS:
            r = m.val(data=y, split="test", imgsz=960, batch=8, conf=0.10, iou=0.6, single_cls=sc, plots=False, verbose=False, workers=4)
            if sc:
                rows.append([tag, name, "사람", round(r.box.mp, 3), round(r.box.mr, 3), round(r.box.map50, 3)])
            else:
                for i, c in enumerate(r.box.ap_class_index):
                    p, rr, ap50, _ = r.box.class_result(i)
                    rows.append([tag, name, m.names[int(c)], round(p, 3), round(rr, 3), round(ap50, 3)])
    with open(a.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["모델", "평가셋", "클래스", "P", "R", "mAP50"]); w.writerows(rows)
    for r in rows: print(*r)


if __name__ == "__main__":
    main()
