"""사건사고 쓰러짐 프레임을 더한 사람 탐지 모델(v4 후보) 학습·평가.

v3(주·야간 통합) best.pt에서 이어 학습한다. 학습 데이터:
  - 사건사고 (convert_night_ir_event.py 출력, 기본 C:/night_ir_event) train 전체
  - 야간 객체데이터 (C:/night_ir_person) train을 파일 이름순 정렬 후 --night-every 장마다 1장 (잊어버림 방지)
  - 주간 CCTV (C:/Object Detection/Data/day_cctv) train 전체
val은 세 데이터의 val 전체.

  python train_daynight_event.py yaml    # 통합 yaml과 야간 재학습 목록만 만들기
  python train_daynight_event.py train   # 학습
  python train_daynight_event.py eval    # v3·v4를 야간·주간·사건사고 test로 평가 → eval.csv, 사건사고 그룹별 Recall

v5 (사건사고 train 절반 머리 블러, 야간 1/2, 3 epoch)
  python scripts/blur_heads.py --data C:/night_ir_event --out C:/night_ir_event_half --splits train --fraction 0.5
  python scripts/blur_heads.py --data C:/night_ir_event --out C:/night_ir_event_blur --splits val,test --fraction 1.0
  python scripts/train_daynight_event.py --name daynight_event_blur_v5_960 --night-every 2 \
      --yaml "C:/Object Detection/Data/data_daynight_event_v5.yaml" --event-train C:/night_ir_event_half/images/train \
      train --epochs 3 --close-mosaic 1
  python scripts/train_daynight_event.py eval --event-blur C:/night_ir_event_blur \
      --models v5=runs/detect/daynight_event_blur_v5_960/weights/best.pt --tag v5

eval 지표
  - P·R·mAP50·mAP50-95: Ultralytics val (각 모델의 F1 최대 conf에서의 P·R)
  - F1 최대 conf, conf 0.10(엔진 운영값)에서의 P·R: val이 저장한 predictions.json을 IoU 0.5로 다시 매칭
  - 사건사고 test: analyze_recall_by_size.py --meta 로 순수 쓰러짐 이벤트 지점별 Recall 등 (summary.txt)
"""
import argparse
import csv
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL_DIR = HERE.parent
sys.path.insert(0, str(HERE))

EVENT = Path("C:/night_ir_event")
NIGHT = Path("C:/night_ir_person")
DAY = Path("C:/Object Detection/Data/day_cctv")
V3 = MODEL_DIR / "runs/detect/daynight_v3_960/weights/best.pt"
YAML = Path("C:/Object Detection/Data/data_daynight_event.yaml")
NAME = "daynight_event_v4_960"
PROJECT = MODEL_DIR / "runs/detect"
OP_CONF = 0.10  # 엔진 어댑터 운영 conf (v3)
IMG_EXTS = (".jpg", ".jpeg", ".png")


def images_in(d):
    return sorted(f for f in os.listdir(d) if f.lower().endswith(IMG_EXTS))


def write_yaml(a):
    for d in (EVENT, NIGHT, DAY):
        for sp in ("train", "val"):
            if not (d / "images" / sp).is_dir():
                raise SystemExit(f"폴더 없음: {d / 'images' / sp}")
    replay = YAML.with_name(f"night_train_every{a.night_every}.txt")
    files = images_in(NIGHT / "images/train")[::a.night_every]
    replay.write_text("\n".join((NIGHT / "images/train" / f).as_posix() for f in files) + "\n", encoding="utf-8")
    lines = [
        "# 사건사고(쓰러짐 보강) + 야간 객체데이터 일부 + 주간 CCTV",
        "path: ''",
        "train:",
        f"  - '{(Path(a.event_train) if a.event_train else EVENT / 'images/train').as_posix()}'",
        f"  - '{replay.as_posix()}'",
        f"  - '{(DAY / 'images/train').as_posix()}'",
        "val:",
        *[f"  - '{(d / 'images/val').as_posix()}'" for d in (EVENT, NIGHT, DAY)],
        "nc: 1",
        "names: ['person']",
        "",
    ]
    YAML.write_text("\n".join(lines), encoding="utf-8")
    n_ev, n_day = len(images_in(Path(a.event_train) if a.event_train else EVENT / "images/train")), len(images_in(DAY / "images/train"))
    print(f"통합 yaml: {YAML}")
    print(f"train: 사건사고 {n_ev:,} + 야간 {len(files):,} (1/{a.night_every}) + 주간 {n_day:,} = {n_ev + len(files) + n_day:,}")
    return YAML


def train(a):
    from ultralytics import YOLO
    data = write_yaml(a)
    model = YOLO(a.weights or str(V3))
    model.train(
        data=str(data), imgsz=960, batch=a.batch, epochs=a.epochs, patience=a.patience,
        optimizer="SGD", lr0=a.lr0, lrf=0.1, warmup_epochs=0.5, cos_lr=True,
        close_mosaic=a.close_mosaic, workers=8, seed=0, deterministic=True, amp=True,
        project=str(PROJECT), name=a.name, exist_ok=False,
    )


def pr_from_json(ul_json, root, split, confs):
    """predictions.json을 IoU 0.5로 정답과 매칭해 conf별 TP·FP·GT 수와 F1 최대 conf를 구한다."""
    import json
    from PIL import Image
    from analyze_recall_by_size import load_gt, match

    by = defaultdict(list)
    for r in json.load(open(ul_json, encoding="utf-8")):
        x, y, w, h = r["bbox"]
        by[str(r["image_id"])].append([x, y, x + w, y + h, float(r["score"])])
    grid = sorted(set(confs) | {round(0.01 * i, 2) for i in range(1, 61)})
    tp, fp, ngt = defaultdict(int), defaultdict(int), 0
    img_dir, lab_dir = root / "images" / split, root / "labels" / split
    for f in images_in(img_dir):
        with Image.open(img_dir / f) as im:
            w, h = im.size
        st = os.path.splitext(f)[0]
        gts, _ = load_gt(str(lab_dir / f"{st}.txt"), w, h)
        ngt += len(gts)
        for c in grid:
            hit, n_fp = match(gts, by.get(st, []), c)
            tp[c] += sum(hit)
            fp[c] += n_fp

    def pr(c):
        return tp[c] / max(tp[c] + fp[c], 1), tp[c] / max(ngt, 1)

    best = max(grid, key=lambda c: 2 * tp[c] / max(2 * tp[c] + fp[c] + (ngt - tp[c]), 1))
    return {c: pr(c) for c in confs}, best, pr(best)


def evaluate(a):
    from ultralytics import YOLO
    v4 = Path(a.v4) if a.v4 else PROJECT / a.name / "weights/best.pt"
    models = [("v3", V3), ("v4", v4)]
    if a.models:
        models = [(k, Path(v)) for k, v in (x.split("=", 1) for x in a.models.split(","))]
    sets = [("야간 test", "night", NIGHT, NIGHT / "data.yaml"),
            ("주간 test", "day", DAY, DAY / "data_day.yaml"),
            ("사건사고 test", "event", EVENT, EVENT / "data.yaml")]
    if a.event_blur:
        sets.append(("사건사고 test (머리 블러)", "eventblur", Path(a.event_blur), Path(a.event_blur) / "data.yaml"))
    if a.sets:
        sets = [s for s in sets if s[1] in a.sets.split(",")]
    out_dir = PROJECT / f"{a.name}_eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for mname, w in models:
        if not w.exists():
            print(f"건너뜀(가중치 없음): {mname} {w}")
            continue
        for dname, key, root, dy in sets:
            run = f"eval4_{mname}_{key}"
            m = YOLO(str(w)).val(data=str(dy), split="test", imgsz=960, batch=16, save_json=True,
                                 project=str(PROJECT), name=run, exist_ok=True, plots=False)
            ul_json = PROJECT / run / "predictions.json"
            at, best, (bp, br) = pr_from_json(ul_json, root, "test", [OP_CONF])
            p10, r10 = at[OP_CONF]
            rows.append([mname, dname, f"{m.box.mp:.3f}", f"{m.box.mr:.3f}", f"{m.box.map50:.3f}", f"{m.box.map:.3f}",
                         f"{best:.2f}", f"{bp:.3f}", f"{br:.3f}", f"{p10:.3f}", f"{r10:.3f}", run])
            print(rows[-1], flush=True)
            if key in ("event", "eventblur", "night"):
                cmd = [sys.executable, str(HERE / "analyze_recall_by_size.py"), "--model", mname, "--data", str(root),
                       "--out", str(out_dir / f"{mname}_{key}"), "--ul-json", str(ul_json),
                       "--confs", f"{OP_CONF},{best:.2f},f1", "--vis", "0"]
                if key in ("event", "eventblur"):
                    cmd += ["--meta", str(EVENT / "meta.csv")]
                subprocess.run(cmd, check=True)
    out = out_dir / f"eval{'_' + a.tag if a.tag else ''}.csv"
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow(["모델", "데이터", "P", "R", "mAP50", "mAP50-95", "F1 최대 conf", "P@F1최대", "R@F1최대",
                     f"P@{OP_CONF}", f"R@{OP_CONF}", "결과 폴더"])
        wr.writerows(rows)
    print(f"\n평가 요약: {out}")


def main():
    global EVENT, NIGHT, DAY, V3, YAML
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", default=str(EVENT), help="사건사고 YOLO 데이터셋 루트 (convert_night_ir_event.py 출력)")
    ap.add_argument("--night", default=str(NIGHT), help="야간 IR YOLO 데이터셋 루트")
    ap.add_argument("--day", default=str(DAY), help="주간 CCTV YOLO 데이터셋 루트")
    ap.add_argument("--v3", default=str(V3), help="v3 가중치 (이어 학습 시작점, 비교 기준)")
    ap.add_argument("--yaml", default=str(YAML), help="만들 통합 data yaml 경로")
    ap.add_argument("--night-every", type=int, default=3, help="야간 train에서 몇 장마다 1장 쓸지")
    ap.add_argument("--name", default=NAME)
    ap.add_argument("--event-train", default="", help="사건사고 train 이미지 폴더 (기본: --event/images/train, v5는 머리 블러 절반 사본)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("yaml")
    t = sub.add_parser("train")
    t.add_argument("--weights", default="", help="시작 가중치 (기본: --v3)")
    t.add_argument("--epochs", type=int, default=6)
    t.add_argument("--patience", type=int, default=3)
    t.add_argument("--batch", type=int, default=16)
    t.add_argument("--lr0", type=float, default=0.001)
    t.add_argument("--close-mosaic", type=int, default=2)
    e = sub.add_parser("eval")
    e.add_argument("--v4", default="", help="v4 가중치 (기본: runs/detect/<name>/weights/best.pt)")
    e.add_argument("--models", default="", help="모델이름=가중치 쉼표 목록 (주면 v3·v4 기본값 대신)")
    e.add_argument("--event-blur", default="", help="머리 블러 평가 사본 루트 (blur_heads.py 출력)")
    e.add_argument("--sets", default="", help="평가할 데이터 키 쉼표 목록 (night,day,event,eventblur)")
    e.add_argument("--tag", default="", help="eval_<tag>.csv 로 저장")
    a = ap.parse_args()
    EVENT, NIGHT, DAY, V3, YAML = Path(a.event), Path(a.night), Path(a.day), Path(a.v3), Path(a.yaml)
    if a.cmd == "yaml":
        write_yaml(a)
    elif a.cmd == "train":
        train(a)
    else:
        evaluate(a)


if __name__ == "__main__":
    main()
