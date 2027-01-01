"""원본 / v2 / v2b 평가 라벨로 v6·v7을 같은 방식(model.val, imgsz 960)으로 평가한다 (WBS 4.9).

  py -3.11 eval_v2.py --models v6=<best.pt> v7=<best.pt> --out <결과 폴더>
결과: <out>/eval_v2.csv (라벨·모델·split·지점·클래스별 P/R/mAP50/mAP50-95)
"""
import argparse, csv, os
from ultralytics import YOLO

rows = []
a = None


def main():
    global a

    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--roots", nargs="+", default=["orig=D:/Data/fall_2class", "v2=D:/Data/fall_2class_eval_v2", "v2b=D:/Data/fall_2class_eval_v2b"])
    ap.add_argument("--groups", nargs="+", default=["R00006", "R00002", "R00003", "R00007", "cauca"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--batch", type=int, default=8)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    global rows
    rows = []


    def run(model, yaml, split, tag):
        r = model.val(data=yaml, split=split, imgsz=960, batch=a.batch, project=a.out, name=tag, exist_ok=True, plots=False, verbose=False)
        out = []
        for i, c in enumerate(r.box.ap_class_index):
            p, rc, m50, m = r.box.class_result(i)
            out.append((model.names[int(c)], p, rc, m50, m))
        return out


    for rt in a.roots:
        lab, root = rt.split("=", 1)
        yaml = os.path.join(root, "data.yaml")
        for sp in ("val", "test"):
            imgs = sorted(os.listdir(os.path.join(root, "images", sp)))
            for g in a.groups:  # 지점별 목록과 yaml
                sel = [i for i in imgs if g.lower() in i.lower()]
                if not sel:
                    continue
                lst = os.path.join(a.out, "lists", f"{lab}_{sp}_{g}.txt")
                os.makedirs(os.path.dirname(lst), exist_ok=True)
                open(lst, "w", encoding="utf-8").write("\n".join(f"{root}/images/{sp}/{i}".replace("\\", "/") for i in sel) + "\n")
                open(lst[:-4] + ".yaml", "w", encoding="utf-8").write(f"path: {root}\ntrain: {lst}\nval: {lst}\ntest: {lst}\nnc: 2\nnames: ['person', 'fall']\n".replace("\\", "/"))
        for mt in a.models:
            mk, w = mt.split("=", 1)
            model = YOLO(w)
            for sp in ("val", "test"):
                for cls, p, rc, m50, m in run(model, yaml, sp, f"{lab}_{mk}_{sp}"):
                    rows.append([lab, mk, sp, "전체", cls, round(p, 3), round(rc, 3), round(m50, 3), round(m, 3)])
                for g in a.groups:
                    gy = os.path.join(a.out, "lists", f"{lab}_{sp}_{g}.yaml")
                    if os.path.exists(gy):
                        for cls, p, rc, m50, m in run(model, gy, "val", f"{lab}_{mk}_{sp}_{g}"):
                            rows.append([lab, mk, sp, g, cls, round(p, 3), round(rc, 3), round(m50, 3), round(m, 3)])
                print(lab, mk, sp, "done", flush=True)
            with open(os.path.join(a.out, "eval_v2.csv"), "w", newline="", encoding="utf-8-sig") as f:
                w_ = csv.writer(f); w_.writerow(["라벨", "모델", "split", "지점", "클래스", "P", "R", "mAP50", "mAP50-95"]); w_.writerows(rows)
    print("결과:", os.path.join(a.out, "eval_v2.csv"))


if __name__ == "__main__":  # Windows 데이터 로더 멀티프로세싱에 필요
    main()
