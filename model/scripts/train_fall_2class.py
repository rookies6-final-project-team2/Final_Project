"""쓰러짐 2클래스(0 person, 1 fall) 탐지 모델(v6 후보) 학습·평가 (WBS 4.9).

v4(현재 시연 모델, 1클래스) best.pt에서 이어 학습한다. 분류 출력층은 클래스 수가 달라 새로 시작하고 나머지는 이어받는다.
학습 데이터:
  - 쓰러짐 2클래스 (convert_fall_2class.py 출력, 기본 D:/Data/fall_2class) train 전체를 --fall-repeat 번 반복
  - 야간 객체데이터 (C:/night_ir_person) train을 파일 이름순 정렬 후 --night-every 장마다 1장 (잊어버림 방지)
  - 주간 CCTV (C:/Object Detection/Data/day_cctv) train 전체
  사건사고 1클래스 데이터셋(C:/night_ir_event)은 쓰지 않는다. 쓰러짐이 섞인 다른 이벤트에서 쓰러진 사람이
  person 으로 라벨돼 있어 fall 과 부딪치기 때문이다. 그 이미지 중 쓸 수 있는 것은 fall_2class 에 들어 있다.
val은 세 데이터의 val 전체.

  python scripts/train_fall_2class.py yaml    # 통합 yaml과 학습 목록만 만들기
  python scripts/train_fall_2class.py train   # 학습
  python scripts/train_fall_2class.py eval    # v4·v6 비교 → eval.csv

eval
  - 사람 Recall (클래스 무관): 야간·주간·fall_2class test를 single_cls 로 평가. v4와 같은 기준으로 비교한다.
    P·R·mAP는 Ultralytics val, P@0.10·R@0.10은 predictions.json을 IoU 0.5로 다시 매칭(엔진 운영 conf).
  - 클래스별: fall_2class test를 2클래스로 평가해 person·fall 각각의 P·R·mAP50 (v6만)
"""
import argparse
import csv
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODEL_DIR = HERE.parent
sys.path.insert(0, str(HERE))
from train_daynight_event import OP_CONF, images_in, pr_from_json  # noqa: E402

FALL = Path("D:/Data/fall_2class")
NIGHT = Path("C:/night_ir_person")
DAY = Path("C:/Object Detection/Data/day_cctv")
V4 = MODEL_DIR / "runs/detect/daynight_event_v4_960/weights/best.pt"
YAML = Path("D:/Data/fall_2class/data_fall_2class_mix.yaml")
NAME = "fall_2class_v6_960"
PROJECT = MODEL_DIR / "runs/detect"
NAMES = "['person', 'fall']"


def check_same_drive():
    """Windows에서 val 이미지가 여러 드라이브에 나뉘면 Ultralytics 검증이 os.path.commonpath 에서
    'Paths don't have the same drive' 로 멈춘다(첫 epoch 학습이 끝난 뒤라 시간을 버림). 미리 막는다."""
    drives = {(Path(d).drive or Path(os.path.abspath(d)).drive).upper() for d in (FALL, NIGHT, DAY)}
    if len(drives) > 1:
        raise SystemExit(
            f"데이터 폴더가 서로 다른 드라이브에 있습니다: {sorted(drives)}\n"
            "검증 단계에서 오류가 나므로, 다른 드라이브의 폴더를 같은 드라이브의 연결 폴더(junction)로 지정하세요.\n"
            "  예) New-Item -ItemType Junction -Path C:\\Users\\<me>\\fall_2class -Target D:\\Data\\fall_2class\n"
            "      그 뒤 --fall C:/Users/<me>/fall_2class --yaml C:/Users/<me>/fall_2class/data_fall_2class_mix.yaml")


def write_yaml(a):
    check_same_drive()
    for d in (FALL, NIGHT, DAY):
        for sp in ("train", "val"):
            if not (d / "images" / sp).is_dir():
                raise SystemExit(f"폴더 없음: {d / 'images' / sp}")
    # 야간 2클래스(make_night_2class.py 결과, --night C:/night_ir_2class)는 lists/<split>.txt에 제외 이미지를 뺀 목록이 있다.
    # 목록 안 경로(.../night_ir_2class/images/...)를 그대로 써야 라벨을 night_ir_2class/labels에서 읽는다.
    night_split_lists = {sp: NIGHT / "lists" / f"{sp}.txt" for sp in ("train", "val")}
    use_night_lists = all(v.is_file() for v in night_split_lists.values())
    if use_night_lists:
        night_all = [x for x in night_split_lists["train"].read_text(encoding="utf-8").splitlines() if x.strip()]
        night_paths = sorted(night_all, key=lambda x: Path(x).name)[::a.night_every]
    else:
        night_paths = [(NIGHT / "images/train" / f).as_posix() for f in images_in(NIGHT / "images/train")][::a.night_every]
    night_files = night_paths
    night_list = YAML.with_name(f"{'night2c' if use_night_lists else 'night'}_train_every{a.night_every}.txt")
    night_list.write_text("\n".join(night_paths) + "\n", encoding="utf-8")
    fall_files = images_in(FALL / "images/train")
    fall_list = YAML.with_name(f"fall_train_x{a.fall_repeat}.txt")
    paths = [(FALL / "images/train" / f).as_posix() for f in fall_files]
    fall_list.write_text("\n".join(paths * a.fall_repeat) + "\n", encoding="utf-8")
    # val은 폴더 대신 이미지 경로 목록(txt)으로 준다. Ultralytics가 yaml 경로를 resolve()하면서
    # junction을 실제 드라이브(D:)로 바꿔 버리기 때문이다. txt 안의 경로는 resolve하지 않는다.
    val_lists = []
    for key, d in (("fall", FALL), ("night", NIGHT), ("day", DAY)):
        vl = YAML.with_name(f"{'night2c' if key == 'night' and use_night_lists else key}_val.txt")
        if key == "night" and use_night_lists:
            vl.write_text(night_split_lists["val"].read_text(encoding="utf-8"), encoding="utf-8")
        else:
            vl.write_text("\n".join((d / "images/val" / f).as_posix() for f in images_in(d / "images/val")) + "\n", encoding="utf-8")
        val_lists.append(vl)
    lines = [
        "# 쓰러짐 2클래스(fall_2class) + 야간 객체데이터 일부 + 주간 CCTV (주간은 class 0, 야간은 2클래스 목록이면 person·fall)",
        "path: ''",
        "train:",
        f"  - '{fall_list.as_posix()}'",
        f"  - '{night_list.as_posix()}'",
        f"  - '{(DAY / 'images/train').as_posix()}'",
        "val:",
        *[f"  - '{v.as_posix()}'" for v in val_lists],
        "nc: 2",
        f"names: {NAMES}",
        "",
    ]
    YAML.write_text("\n".join(lines), encoding="utf-8")
    n_day = len(images_in(DAY / "images/train"))
    n_fall = len(fall_files) * a.fall_repeat
    print(f"통합 yaml: {YAML}")
    print(f"야간 데이터: {'2클래스 목록 ' + str(night_split_lists['train']) if use_night_lists else '원본 폴더(person만) ' + str(NIGHT)}")
    print(f"train: fall_2class {len(fall_files):,} x{a.fall_repeat} + 야간 {len(night_files):,} (1/{a.night_every}) "
          f"+ 주간 {n_day:,} = {n_fall + len(night_files) + n_day:,}")
    return YAML


def eval_yaml(root, name):
    """1클래스 test 세트도 2클래스 모델로 평가할 수 있게 nc 2 yaml을 따로 만든다 (라벨은 그대로 class 0)."""
    p = YAML.with_name(f"eval_{name}.yaml")
    p.write_text(f"path: '{root.as_posix()}'\ntrain: images/train\nval: images/val\ntest: images/test\n"
                 f"nc: 2\nnames: {NAMES}\n", encoding="utf-8")
    return p


def precheck_val(data):
    """학습 전에 Ultralytics와 같은 방식으로 val 경로를 읽어 commonpath가 되는지 확인한다(몇 초)."""
    from ultralytics.data.utils import check_det_dataset
    vals = check_det_dataset(str(data))["val"]
    vals = vals if isinstance(vals, list) else [vals]
    parents = set()
    for v in map(Path, vals):
        if v.is_dir():
            parents.add(str(v.absolute()))
        else:
            for line in v.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    parents.add(str(Path(line.strip()).absolute().parent))
    try:
        root = os.path.commonpath(sorted(parents))
    except ValueError:
        raise SystemExit(f"val 경로가 여러 드라이브에 걸쳐 있어 검증에서 멈춥니다: {sorted(parents)[:5]}")
    print(f"val 경로 확인 통과: {root}")


def train(a):
    from ultralytics import YOLO
    data = write_yaml(a)
    precheck_val(data)
    model = YOLO(a.weights or str(V4))
    model.train(
        data=str(data), imgsz=960, batch=a.batch, epochs=a.epochs, patience=a.patience,
        optimizer="SGD", lr0=a.lr0, lrf=0.1, warmup_epochs=a.warmup, cos_lr=True,
        close_mosaic=a.close_mosaic, workers=a.workers, seed=0, deterministic=True, amp=True,
        project=str(PROJECT), name=a.name, exist_ok=False,
    )


def evaluate(a):
    from ultralytics import YOLO
    v6 = Path(a.v6) if a.v6 else PROJECT / a.name / "weights/best.pt"
    models = [("v4", V4), ("v6", v6)]
    if a.models:
        models = [(k, Path(v)) for k, v in (x.split("=", 1) for x in a.models.split(","))]
    sets = [("야간 test", "night", NIGHT), ("주간 test", "day", DAY), ("쓰러짐 2클래스 test", "fall", FALL)]
    if a.sets:
        sets = [s for s in sets if s[1] in a.sets.split(",")]
    out_dir = PROJECT / f"{a.name}_eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, cls_rows = [], []
    for mname, w in models:
        if not w.exists():
            print(f"건너뜀(가중치 없음): {mname} {w}")
            continue
        model = YOLO(str(w))
        two_class = len(model.names) == 2
        for dname, key, root in sets:
            # 사람 Recall (클래스 무관)
            run = f"eval6_{mname}_{key}_agnostic"
            dy = eval_yaml(root, key) if two_class else _one_class_yaml(root, key)
            m = model.val(data=str(dy), split="test", imgsz=960, batch=16, save_json=True, single_cls=True,
                          project=str(PROJECT), name=run, exist_ok=True, plots=False)
            at, best, (bp, br) = pr_from_json(PROJECT / run / "predictions.json", root, "test", [OP_CONF])
            p10, r10 = at[OP_CONF]
            rows.append([mname, dname, "클래스 무관", f"{m.box.mp:.3f}", f"{m.box.mr:.3f}", f"{m.box.map50:.3f}",
                         f"{m.box.map:.3f}", f"{best:.2f}", f"{bp:.3f}", f"{br:.3f}", f"{p10:.3f}", f"{r10:.3f}", run])
            print(rows[-1], flush=True)
            # 클래스별 (2클래스 모델, 쓰러짐 2클래스 test)
            if two_class and key == "fall":
                run = f"eval6_{mname}_{key}_2class"
                m = model.val(data=str(root / "data.yaml"), split="test", imgsz=960, batch=16,
                              project=str(PROJECT), name=run, exist_ok=True, plots=True)
                for ci, cname in model.names.items():
                    if ci in m.box.ap_class_index:
                        p, r, ap50, ap = m.box.class_result(list(m.box.ap_class_index).index(ci))
                        cls_rows.append([mname, cname, f"{p:.3f}", f"{r:.3f}", f"{ap50:.3f}", f"{ap:.3f}", run])
                        print(cls_rows[-1], flush=True)
    tag = f"_{a.tag}" if a.tag else ""
    with open(out_dir / f"eval{tag}.csv", "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow(["모델", "데이터", "기준", "P", "R", "mAP50", "mAP50-95", "F1 최대 conf", "P@F1최대", "R@F1최대",
                     f"P@{OP_CONF}", f"R@{OP_CONF}", "결과 폴더"])
        wr.writerows(rows)
    with open(out_dir / f"eval_class{tag}.csv", "w", newline="", encoding="utf-8-sig") as f:
        wr = csv.writer(f)
        wr.writerow(["모델", "클래스", "P", "R", "mAP50", "mAP50-95", "결과 폴더"])
        wr.writerows(cls_rows)
    print(f"\n평가 요약: {out_dir / f'eval{tag}.csv'}, {out_dir / f'eval_class{tag}.csv'}")


def _one_class_yaml(root, key):
    p = YAML.with_name(f"eval1_{key}.yaml")
    p.write_text(f"path: '{root.as_posix()}'\ntrain: images/train\nval: images/val\ntest: images/test\n"
                 "nc: 1\nnames: ['person']\n", encoding="utf-8")
    return p


def main():
    global FALL, NIGHT, DAY, V4, YAML, PROJECT
    ap = argparse.ArgumentParser()
    ap.add_argument("--fall", default=str(FALL), help="쓰러짐 2클래스 데이터셋 루트 (convert_fall_2class.py 출력)")
    ap.add_argument("--night", default=str(NIGHT), help="야간 IR YOLO 데이터셋 루트")
    ap.add_argument("--day", default=str(DAY), help="주간 CCTV YOLO 데이터셋 루트")
    ap.add_argument("--v4", default=str(V4), help="v4 가중치 (이어 학습 시작점, 비교 기준)")
    ap.add_argument("--yaml", default=str(YAML), help="만들 통합 data yaml 경로")
    ap.add_argument("--night-every", type=int, default=3, help="야간 train에서 몇 장마다 1장 쓸지")
    ap.add_argument("--fall-repeat", type=int, default=2, help="fall_2class train을 몇 번 반복해 넣을지 (fall 비중 보강)")
    ap.add_argument("--name", default=NAME)
    ap.add_argument("--project", default=str(PROJECT), help="학습·평가 결과 폴더 (기본: model/runs/detect)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("yaml")
    t = sub.add_parser("train")
    t.add_argument("--weights", default="", help="시작 가중치 (기본: --v4)")
    t.add_argument("--epochs", type=int, default=10)
    t.add_argument("--patience", type=int, default=4)
    t.add_argument("--batch", type=int, default=16)
    t.add_argument("--lr0", type=float, default=0.002)
    t.add_argument("--warmup", type=float, default=1.0)
    t.add_argument("--close-mosaic", type=int, default=2)
    t.add_argument("--workers", type=int, default=8)
    e = sub.add_parser("eval")
    e.add_argument("--v6", default="", help="v6 가중치 (기본: runs/detect/<name>/weights/best.pt)")
    e.add_argument("--models", default="", help="모델이름=가중치 쉼표 목록 (주면 v4·v6 기본값 대신)")
    e.add_argument("--sets", default="", help="평가할 데이터 키 쉼표 목록 (night,day,fall)")
    e.add_argument("--tag", default="", help="eval_<tag>.csv 로 저장")
    a = ap.parse_args()
    FALL, NIGHT, DAY, V4, YAML = Path(a.fall), Path(a.night), Path(a.day), Path(a.v4), Path(a.yaml)
    PROJECT = Path(a.project)
    if a.cmd == "yaml":
        write_yaml(a)
    elif a.cmd == "train":
        train(a)
    else:
        evaluate(a)


if __name__ == "__main__":
    main()
