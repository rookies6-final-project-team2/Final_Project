"""주·야간 통합 사람 탐지 모델(v3) 학습·평가.

야간 IR v2(best.pt)에서 이어 학습하며, 야간 IR(C:/night_ir_person)과 주간 CCTV(C:/Object Detection/Data/day_cctv)를
합친 데이터를 쓴다. 두 데이터셋 모두 지점(카메라 위치) 단위로 train/val/test를 나눠 둔 상태다.

  python train_daynight.py yaml      # 통합 data yaml만 만들기
  python train_daynight.py train     # 학습 (yaml도 함께 만듦)
  python train_daynight.py eval      # v3·v2·사전학습 모델을 야간 test·주간 test로 평가

경로는 아래 기본값을 쓰며, 다른 PC에서는 --night, --day, --v2, --pretrained, --yaml 로 바꾼다.
  python train_daynight.py --night D:/night_ir_person --day D:/day_cctv train
"""
import argparse
import csv
from pathlib import Path

NIGHT = Path("C:/night_ir_person")
DAY = Path("C:/Object Detection/Data/day_cctv")
V2 = Path.home() / "runs/detect/night_ir_v2_960/weights/best.pt"
PRETRAINED = Path.home() / "yolo26s.pt"
YAML = Path("C:/Object Detection/Data/data_daynight.yaml")
NAME = "daynight_v3_960"


def write_yaml(path=None):
    path = Path(path or YAML)
    lines = ["# 주·야간 통합 (야간 IR v2 데이터 + 주간 CCTV)", "path: ''"]
    for split in ("train", "val", "test"):
        lines.append(f"{split}:")
        for root in (NIGHT, DAY):
            d = root / "images" / split
            if not d.is_dir():
                raise SystemExit(f"폴더 없음: {d}")
            lines.append(f"  - '{d.as_posix()}'")
    lines += ["nc: 1", "names: ['person']", ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"통합 yaml: {path}")
    return path


def train(a):
    from ultralytics import YOLO
    data = write_yaml()
    model = YOLO(a.weights or str(V2))
    model.train(
        data=str(data), imgsz=960, batch=a.batch, epochs=a.epochs, patience=5,
        optimizer="SGD", lr0=a.lr0, lrf=0.1, warmup_epochs=0.5, cos_lr=True,
        close_mosaic=3, workers=8, seed=0, deterministic=True, amp=True,
        name=NAME, exist_ok=False,
    )


def evaluate(a):
    from ultralytics import YOLO
    night_yaml = NIGHT / "data.yaml"
    day_yaml = DAY / "data_day.yaml"
    v3 = Path(a.v3) if a.v3 else Path.home() / f"runs/detect/{NAME}/weights/best.pt"
    models = [("v3", v3, None), ("v2", V2, None), ("yolo26s 사전학습", PRETRAINED, [0])]  # 사전학습은 COCO person(0)만
    rows = []
    for mname, w, classes in models:
        if not w.exists():
            print(f"건너뜀(가중치 없음): {mname} {w}")
            continue
        for dname, dy in (("야간 test", night_yaml), ("주간 test", day_yaml)):
            if mname == "yolo26s 사전학습" and dname == "야간 test":
                continue
            run = f"eval_{mname.split()[0]}_{'night' if '야간' in dname else 'day'}"
            m = YOLO(str(w)).val(data=str(dy), split="test", imgsz=960, batch=16, classes=classes,
                                 save_json=True, name=run, exist_ok=True, plots=False)
            p, r, m50, m5095 = m.box.mp, m.box.mr, m.box.map50, m.box.map
            rows.append([mname, dname, f"{p:.3f}", f"{r:.3f}", f"{m50:.3f}", f"{m5095:.3f}", run])
            print(rows[-1])
    out = Path.home() / "runs/detect" / f"{NAME}_eval.csv"
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["모델", "데이터", "P", "R", "mAP50", "mAP50-95", "결과 폴더"])
        w.writerows(rows)
    print(f"\n평가 요약: {out}")


def main():
    global NIGHT, DAY, V2, PRETRAINED, YAML
    ap = argparse.ArgumentParser()
    ap.add_argument("--night", default=str(NIGHT), help="야간 IR YOLO 데이터셋 루트 (images/, labels/, data.yaml)")
    ap.add_argument("--day", default=str(DAY), help="주간 CCTV YOLO 데이터셋 루트 (prepare_day_cctv.py 출력)")
    ap.add_argument("--v2", default=str(V2), help="야간 v2 가중치")
    ap.add_argument("--pretrained", default=str(PRETRAINED), help="사전학습 yolo26s.pt")
    ap.add_argument("--yaml", default=str(YAML), help="만들 통합 data yaml 경로")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("yaml")
    t = sub.add_parser("train")
    t.add_argument("--weights", default="", help="시작 가중치 (기본: --v2)")
    t.add_argument("--epochs", type=int, default=10)
    t.add_argument("--batch", type=int, default=16)
    t.add_argument("--lr0", type=float, default=0.002)
    e = sub.add_parser("eval")
    e.add_argument("--v3", default="")
    a = ap.parse_args()
    NIGHT, DAY, V2, PRETRAINED, YAML = Path(a.night), Path(a.day), Path(a.v2), Path(a.pretrained), Path(a.yaml)
    if a.cmd == "yaml":
        write_yaml()
    elif a.cmd == "train":
        train(a)
    else:
        evaluate(a)


if __name__ == "__main__":
    main()
