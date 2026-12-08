"""
이미 변환해 둔 데이터셋(예: C:\\night_ir_person)에서 재현용 분할 목록을 만든다.
이미지는 건드리지 않고 파일 이름 목록만 쓴다.

출력 (<data>/splits/)
  train.txt, val.txt, test.txt  각 split의 이미지 파일 이름 (정렬)
  excluded.txt                  failed_images.csv 의 손상 이미지 (파일 이름의 'IR_' 이후 부분)
  summary.txt                   split별 이미지·라벨 수와 짝이 안 맞는 파일

사용 예
  python make_split_manifest.py --data C:\\night_ir_person
"""
import argparse
import csv
import os


def ex_key(name):
    b = os.path.splitext(os.path.basename(name.replace("\\", "/")))[0]
    i = b.find("IR_")
    return b[i:] if i >= 0 else b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    args = ap.parse_args()
    out = os.path.join(args.data, "splits")
    os.makedirs(out, exist_ok=True)
    lines = []
    for sp in ("train", "val", "test"):
        imgs = sorted(f for f in os.listdir(os.path.join(args.data, "images", sp))
                      if f.lower().endswith((".jpg", ".jpeg", ".png")))
        labs = {os.path.splitext(f)[0] for f in os.listdir(os.path.join(args.data, "labels", sp)) if f.endswith(".txt")}
        stems = {os.path.splitext(f)[0] for f in imgs}
        with open(os.path.join(out, f"{sp}.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(imgs) + "\n")
        lines.append(f"{sp}: 이미지 {len(imgs):,}, 라벨 {len(labs):,}, "
                     f"라벨 없는 이미지 {len(stems - labs)}, 이미지 없는 라벨 {len(labs - stems)}")
        for n in sorted(labs - stems)[:5]:
            lines.append(f"    이미지 없는 라벨: {n}.txt")
    keys = []
    fp = os.path.join(args.data, "failed_images.csv")
    if os.path.exists(fp):
        with open(fp, encoding="utf-8-sig") as f:
            keys = sorted({ex_key(r["image"]) for r in csv.DictReader(f)})
    with open(os.path.join(out, "excluded.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(keys) + ("\n" if keys else ""))
    lines.append(f"excluded: {len(keys)}장")
    text = "\n".join(lines)
    print(text)
    open(os.path.join(out, "summary.txt"), "w", encoding="utf-8").write(text + "\n")
    print(f"→ {out}")


if __name__ == "__main__":
    main()
