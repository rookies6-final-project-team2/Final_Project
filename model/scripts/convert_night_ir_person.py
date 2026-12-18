"""
AI Hub '야간 사건 사고 대응을 위한 IR 열화상 데이터셋' (객체데이터이미지)
→ YOLO 사람 단일 클래스 데이터셋 변환

규칙
  1) 원본은 건드리지 않고 출력 폴더에 새로 만든다 (복사 또는 하드링크).
  2) camera_type == "IR" 인 이미지만 쓴다 (열화상 THERM 제외).
  3) 라벨이 모두 "사람"인 이미지만 쓴다. 탑승자(오토바이·자전거·킥보드 탄 사람)가
     하나라도 있으면 이미지째 제외한다. (--keep-empty 를 주면 객체 0개 이미지도 배경으로 포함)
  4) AI Hub의 Training/Validation 구분은 쓰지 않고 둘을 합친 뒤,
     카메라 단위로 train/val/test 를 나눈다 (같은 카메라가 두 split에 섞이지 않음).
     카메라 ID는 장면 폴더 이름 IR_<카메라>_<날짜>_<시> 의 <카메라> (예: A16019_2).
     --group-by site 를 주면 같은 지점(A16019)의 카메라들을 한 묶음으로 나눈다.

출력
  <out>/images/{train,val,test}/*.jpg
  <out>/labels/{train,val,test}/*.txt   (class 0, 정규화 cx cy w h)
  <out>/data.yaml
  <out>/split_cameras.csv               (카메라 또는 지점 → split, 이미지·박스 수)
  <out>/splits/train.txt, val.txt, test.txt  (split별 이미지 파일 이름 목록, 재현 확인용)
  <out>/splits/excluded.txt             (손상·지정으로 제외한 이미지 파일 이름)

재현 (다른 PC에서 같은 분할 만들기)
  --split-file 에 기존 split_cameras.csv 를, --exclude-file 에 excluded.txt 를 주면
  seed와 상관없이 같은 지점이 같은 split으로 가고 같은 이미지가 빠진다.
  python convert_night_ir_person.py --src <Night> --out <출력> --group-by site --split-file split_cameras.csv --exclude-file excluded.txt
  <out>/report.txt                      (필터링 통계)

사용 예 (Windows, PowerShell)
  # 1) 먼저 통계만 확인 (파일 복사 없음)
  python convert_night_ir_person.py --src "<Night 폴더>" --out "D:\\night_ir_person" --dry-run
  # 2) 실제 변환
  python convert_night_ir_person.py --src "<Night 폴더>" --out "<출력 폴더>"
"""
import argparse
import csv
import json
import os
import random
import shutil
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

PERSON = "사람"
IMG_EXTS = (".jpg", ".jpeg", ".png")


def load_json(path):
    for enc in ("utf-8-sig", "utf-8", "cp949"):
        try:
            with open(path, encoding=enc) as f:
                return json.load(f)
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
    raise ValueError(f"JSON 읽기 실패: {path}")


def label_to_image_path(label_path):
    """라벨 경로 → 원천 이미지 경로.
    ...\\라벨링데이터\\TL_객체데이터이미지_0\\객체데이터이미지\\<장면>\\<video>\\x.json
    ...\\원천데이터\\TS_객체데이터이미지_0\\TS_객체데이터이미지\\객체데이터이미지\\<장면>\\<video>\\x.jpg
    """
    parts = os.path.normpath(label_path).split(os.sep)
    i = parts.index("라벨링데이터")
    bundle = parts[i + 1]                      # TL_객체데이터이미지_0 / VL_...
    src_bundle = bundle.replace("TL_", "TS_", 1).replace("VL_", "VS_", 1)
    inner = src_bundle.rsplit("_", 1)[0]       # TS_객체데이터이미지
    rest = parts[i + 2:]                       # 객체데이터이미지\<장면>\<video>\x.json
    base = os.path.splitext(rest[-1])[0]
    cand_dirs = [
        os.sep.join(parts[:i] + ["원천데이터", src_bundle, inner] + rest[:-1]),
        os.sep.join(parts[:i] + ["원천데이터", src_bundle] + rest[:-1]),
    ]
    for d in cand_dirs:
        for ext in IMG_EXTS:
            p = os.path.join(d, base + ext)
            if os.path.exists(p):
                return p
    return None


_INDEX = {}
ZIP_TAG = "zip::"


def _zip_name(info):
    """AI Hub zip은 한글 파일명이 cp949로 들어 있는 경우가 있어 바로잡는다."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("cp949")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return info.filename


def find_image_anywhere(src_split_dir, label_path, use_zip=True):
    """규칙 경로로 못 찾으면 원천데이터 아래 전체를 한 번 훑어 파일 이름으로 찾는다.
    풀린 이미지가 없으면 zip 안의 목록에서도 찾는다(압축 해제 없이 필요한 이미지만 꺼냄)."""
    if src_split_dir not in _INDEX:
        idx = {}
        root = os.path.join(src_split_dir, "원천데이터")
        zips = []
        for dp, _, fs in os.walk(root):
            for f in fs:
                lf = f.lower()
                if lf.endswith(IMG_EXTS):
                    idx[os.path.splitext(f)[0]] = os.path.join(dp, f)
                elif lf.endswith(".zip"):
                    zips.append(os.path.join(dp, f))
        n_files = len(idx)
        n_zip = 0
        if use_zip:
            import zipfile
            for zp in sorted(zips):
                try:
                    with zipfile.ZipFile(zp) as z:
                        for info in z.infolist():
                            nm = _zip_name(info)
                            if nm.lower().endswith(IMG_EXTS):
                                key = os.path.splitext(os.path.basename(nm.replace("\\", "/")))[0]
                                if key not in idx:
                                    idx[key] = f"{ZIP_TAG}{zp}{ZIP_TAG}{info.filename}"
                                    n_zip += 1
                except zipfile.BadZipFile:
                    print(f"    [경고] 손상된 zip: {zp}")
        _INDEX[src_split_dir] = idx
        print(f"  [색인] {root}: 풀린 이미지 {n_files:,}개, zip {len(zips)}개 안의 이미지 {n_zip:,}개")
    return _INDEX[src_split_dir].get(os.path.splitext(os.path.basename(label_path))[0])


def camera_of(scene, group_by):
    # scene 예: IR_A16019_2_20210813_21
    toks = scene.split("_")
    if len(toks) < 3:
        return scene
    return toks[1] if group_by == "site" else f"{toks[1]}_{toks[2]}"


def to_yolo(ann, w, h):
    lines = []
    for a in ann:
        b = a.get("bndbox") or {}
        x1, y1 = max(0.0, float(b["xmin"])), max(0.0, float(b["ymin"]))
        x2, y2 = min(float(w), float(b["xmax"])), min(float(h), float(b["ymax"]))
        if x2 <= x1 or y2 <= y1:
            continue
        cx, cy = (x1 + x2) / 2 / w, (y1 + y2) / 2 / h
        bw, bh = (x2 - x1) / w, (y2 - y1) / h
        lines.append(f"0 {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
    return lines


def split_cameras(cam_counts, ratios, seed):
    """이미지 수 기준으로 비율에 가깝게 카메라를 배정 (큰 카메라부터 가장 모자란 split에)."""
    cams = sorted(cam_counts.items())  # 폴더 읽는 순서와 무관하게 같은 seed면 같은 결과
    random.Random(seed).shuffle(cams)
    cams.sort(key=lambda x: -x[1])
    total = sum(cam_counts.values())
    target = {k: r * total for k, r in ratios.items()}
    got = {k: 0 for k in ratios}
    assign = {}
    for cam, n in cams:
        k = max(ratios, key=lambda s: (target[s] - got[s]) / max(target[s], 1))
        assign[cam] = k
        got[k] += n
    return assign


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="Night 폴더 (1.Training, 2.Validation 이 있는 곳)")
    ap.add_argument("--out", required=True, help="출력 폴더 (원본과 다른 곳)")
    ap.add_argument("--ratios", default="0.7,0.15,0.15", help="train,val,test 비율")
    ap.add_argument("--group-by", choices=["camera", "site"], default="camera")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--mode", choices=["copy", "link"], default="copy",
                    help="link: 하드링크(같은 드라이브만, 용량 절약)")
    ap.add_argument("--keep-empty", action="store_true", help="객체 0개 IR 이미지도 배경으로 포함")
    ap.add_argument("--dry-run", action="store_true", help="통계만 출력, 파일을 만들지 않음")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--no-zip", action="store_true", help="zip 안의 이미지는 찾지 않음")
    ap.add_argument("--split-file", default="",
                    help="기존 split_cameras.csv (카메라/지점 → split). 주면 seed·비율 대신 이 배정을 그대로 씀")
    ap.add_argument("--exclude-file", default="",
                    help="제외할 이미지 파일 이름 목록 (excluded.txt 또는 failed_images.csv)")
    args = ap.parse_args()

    src, out = os.path.abspath(args.src), os.path.abspath(args.out)
    def ex_key(name):
        # 파일 이름의 'IR_' 이후만 비교 (zip 안 한글 이름이 깨져 저장된 경우도 맞추기 위해)
        b = os.path.splitext(os.path.basename(name.replace("\\", "/")))[0]
        i = b.find("IR_")
        return b[i:] if i >= 0 else b

    exclude = set()
    if args.exclude_file:
        with open(args.exclude_file, encoding="utf-8-sig") as f:
            if args.exclude_file.lower().endswith(".csv"):
                for row in csv.DictReader(f):
                    exclude.add(ex_key(row["image"]))
            else:
                exclude.update(ex_key(l.strip()) for l in f if l.strip())
        print(f"제외 목록: {len(exclude):,}장")
    if out.startswith(src + os.sep) or out == src:
        sys.exit("출력 폴더를 원본(--src) 밖에 지정하세요.")
    r = [float(x) for x in args.ratios.split(",")]
    ratios = dict(zip(["train", "val", "test"], [x / sum(r) for x in r]))

    st = Counter()
    class_cnt = Counter()
    kept = []                     # (img_path, yolo_lines, camera, aihub_split)
    cam_imgs, cam_boxes = Counter(), Counter()
    cam_aihub = defaultdict(set)
    missing_by, found_by = Counter(), Counter()
    missing_ex = defaultdict(list)
    kept_by_split = Counter()

    for aihub_split in ("1.Training", "2.Validation"):
        root = os.path.join(src, aihub_split, "라벨링데이터")
        if not os.path.isdir(root):
            print(f"[경고] 없음: {root}")
            continue
        for dirpath, _, files in os.walk(root):
            for fn in files:
                if not fn.lower().endswith(".json"):
                    continue
                st["json"] += 1
                lp = os.path.join(dirpath, fn)
                try:
                    d = load_json(lp)
                except Exception:
                    st["json_error"] += 1
                    continue
                img = d.get("image", {})
                if str(img.get("camera_type", "")).upper() != "IR":
                    st["not_ir"] += 1
                    continue
                st["ir"] += 1
                ann = d.get("annotation") or []
                names = [a.get("property", {}).get("name") for a in ann]
                class_cnt.update(names)
                if any(n != PERSON for n in names):
                    st["excluded_rider"] += 1
                    continue
                if not ann and not args.keep_empty:
                    st["excluded_empty"] += 1
                    continue
                size = img.get("size", {})
                w, h = size.get("width"), size.get("height")
                if not w or not h:
                    st["no_size"] += 1
                    continue
                ip = label_to_image_path(lp) or find_image_anywhere(os.path.join(src, aihub_split), lp, not args.no_zip)
                if ip is None:
                    st["image_missing"] += 1
                    parts = os.path.normpath(lp).split(os.sep)
                    bundle = parts[parts.index("라벨링데이터") + 1]
                    missing_by[(aihub_split, bundle)] += 1
                    if len(missing_ex[(aihub_split, bundle)]) < 2:
                        missing_ex[(aihub_split, bundle)].append(lp)
                    continue
                found_by[(aihub_split, os.path.normpath(lp).split(os.sep)[os.path.normpath(lp).split(os.sep).index("라벨링데이터") + 1])] += 1
                lines = to_yolo(ann, w, h)
                if ann and not lines:
                    st["bad_box_only"] += 1
                    continue
                if ex_key(lp) in exclude:
                    st["excluded_by_file"] += 1
                    continue
                scene = os.path.basename(os.path.dirname(os.path.dirname(lp)))
                cam = camera_of(scene, args.group_by)
                kept.append((ip, lines, cam, aihub_split))
                cam_imgs[cam] += 1
                cam_boxes[cam] += len(lines)
                cam_aihub[cam].add(aihub_split)
                kept_by_split[aihub_split] += 1
                st["kept"] += 1
                if st["json"] % 20000 == 0:
                    print(f"  읽음 {st['json']:,} / 사용 {st['kept']:,}")

    if missing_by:
        print("\n== 이미지를 못 찾은 라벨 (묶음별) ==")
        for key in sorted(set(missing_by) | set(found_by)):
            print(f"{key[0]} / {key[1]}: 이미지 있음 {found_by[key]:,}, 없음 {missing_by[key]:,}")
            for ex in missing_ex.get(key, []):
                print(f"    예) {ex}")
        print("  → '없음'만 있는 묶음은 원천데이터의 같은 번호 zip(TS_/VS_)이 압축 해제되지 않았을 가능성이 큽니다.\n")

    if not kept:
        sys.exit("사용할 이미지가 없습니다. --src 경로와 압축 해제 상태를 확인하세요.")

    if args.split_file:
        with open(args.split_file, encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        key = "camera" if "camera" in rows[0] else "site"
        assign = {r[key]: r["split"] for r in rows}
        file_is_camera = any("_" in k for k in assign)
        if file_is_camera != (args.group_by == "camera"):
            sys.exit(f"--split-file 은 {'camera' if file_is_camera else 'site'} 기준입니다. --group-by 를 맞춰 주세요.")
        unknown = sorted(c for c in cam_imgs if c not in assign)
        if unknown:
            sys.exit(f"--split-file 에 없는 카메라/지점이 있습니다: {', '.join(unknown[:20])}")
        assign = {c: assign[c] for c in cam_imgs}
        print(f"분할 파일 사용: {args.split_file} ({len(assign)}개)")
    else:
        assign = split_cameras(cam_imgs, ratios, args.seed)
    split_imgs, split_boxes = Counter(), Counter()
    for cam, s in assign.items():
        split_imgs[s] += cam_imgs[cam]
        split_boxes[s] += cam_boxes[cam]
    overlap = sorted(c for c, s in cam_aihub.items() if len(s) > 1)

    rep = [
        "== 필터링 ==",
        f"라벨 JSON           {st['json']:,}",
        f"  열화상 등 비IR    {st['not_ir']:,}",
        f"  IR                {st['ir']:,}",
        f"    탑승자 포함 제외 {st['excluded_rider']:,}",
        f"    객체 0개 제외    {st['excluded_empty']:,}",
        f"    이미지 없음      {st['image_missing']:,}",
        f"    JSON 오류/크기없음/박스오류 {st['json_error']:,}/{st['no_size']:,}/{st['bad_box_only']:,}",
        f"    제외 목록으로 뺌  {st['excluded_by_file']:,}",
        f"  사용 (사람만)     {st['kept']:,}",
        "",
        "== IR 이미지의 객체 클래스 분포 (제외 전) ==",
        *[f"{k}: {v:,}" for k, v in class_cnt.most_common()],
        "",
        f"== 카메라 단위 분할 (group-by={args.group_by}, seed={args.seed}) ==",
        f"카메라 수 {len(cam_imgs)}",
        *[f"{s}: 카메라 {sum(1 for c in assign.values() if c == s)}개, "
          f"이미지 {split_imgs[s]:,} ({split_imgs[s] / st['kept']:.1%}), 박스 {split_boxes[s]:,}"
          for s in ratios],
        "",
        "사용 이미지 출처: " + ", ".join(f"{k} {v:,}" for k, v in sorted(kept_by_split.items())),
        f"AI Hub Training·Validation 양쪽에 모두 있는 카메라: {len(overlap)}개",
        "  (AI Hub 기본 분할을 그대로 쓰면 같은 카메라가 학습·검증에 섞임)",
        "  " + ", ".join(overlap[:30]) + (" ..." if len(overlap) > 30 else ""),
    ]
    print("\n".join(rep))
    if args.dry_run:
        print("\n[dry-run] 파일을 만들지 않았습니다.")
        return

    os.makedirs(out, exist_ok=True)
    for s in ratios:
        os.makedirs(os.path.join(out, "images", s), exist_ok=True)
        os.makedirs(os.path.join(out, "labels", s), exist_ok=True)

    import threading
    import zipfile
    _tl = threading.local()

    def zip_open(zp):
        cache = getattr(_tl, "zips", None)
        if cache is None:
            cache = _tl.zips = {}
        if zp not in cache:
            cache[zp] = zipfile.ZipFile(zp)
        return cache[zp]

    failed = []
    written = []
    failed_lock = threading.Lock()

    def put(item):
        ip, lines, cam, _ = item
        s = assign[cam]
        try:
            if ip.startswith(ZIP_TAG):
                _, zp, member = ip.split(ZIP_TAG, 2)
                info = zip_open(zp).getinfo(member)
                name = os.path.basename(_zip_name(info).replace("\\", "/"))
            else:
                name = os.path.basename(ip)
            dst = os.path.join(out, "images", s, name)
            lab = os.path.join(out, "labels", s, os.path.splitext(name)[0] + ".txt")
            # 이미 있는 파일은 건너뜀. 단 zip에서 꺼낸 파일은 크기가 다르면(중간에 끊긴 파일) 다시 꺼냄
            need = not os.path.exists(dst)
            if not need and ip.startswith(ZIP_TAG) and os.path.getsize(dst) != info.file_size:
                need = True
            if need:
                tmp = dst + ".part"
                try:
                    if ip.startswith(ZIP_TAG):
                        with zip_open(zp).open(member) as fi, open(tmp, "wb") as fo:
                            shutil.copyfileobj(fi, fo, 1 << 20)
                    elif args.mode == "link":
                        try:
                            os.link(ip, tmp)
                        except OSError:
                            shutil.copy2(ip, tmp)
                    else:
                        shutil.copy2(ip, tmp)
                    os.replace(tmp, dst)
                except Exception:
                    for f in (tmp, dst):
                        if os.path.exists(f):
                            os.remove(f)
                    raise
            with open(lab, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + ("\n" if lines else ""))
            with failed_lock:
                written.append((s, name))
            return True
        except Exception as e:
            with failed_lock:
                raw = ip.split(ZIP_TAG)[-1]
                failed.append((raw.encode("cp437", "ignore").decode("cp949", "ignore") if ip.startswith(ZIP_TAG) and not raw.isascii() and "객체" not in raw else raw,
                               s, f"{type(e).__name__}: {e}"))
            return False

    kept.sort(key=lambda k: k[0])
    done = 0
    with ThreadPoolExecutor(args.workers) as ex:
        for _ in ex.map(put, kept, chunksize=64):
            done += 1
            if done % 5000 == 0:
                print(f"  저장 {done:,}/{len(kept):,}")

    if failed:
        with open(os.path.join(out, "failed_images.csv"), "w", encoding="utf-8-sig", newline="") as f:
            wr = csv.writer(f)
            wr.writerow(["image", "split", "error"])
            wr.writerows(failed)
        print(f"\n[경고] 손상·읽기 실패로 건너뛴 이미지 {len(failed):,}장 → failed_images.csv (라벨도 만들지 않음)")
        rep.append(f"손상·읽기 실패로 제외: {len(failed):,}장 (failed_images.csv)")

    sdir = os.path.join(out, "splits")
    os.makedirs(sdir, exist_ok=True)
    for sp in ratios:
        with open(os.path.join(sdir, f"{sp}.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(sorted(n for s_, n in written if s_ == sp)) + "\n")
    with open(os.path.join(sdir, "excluded.txt"), "w", encoding="utf-8") as f:
        names = sorted({ex_key(x[0]) for x in failed} | exclude)
        f.write("\n".join(names) + ("\n" if names else ""))

    with open(os.path.join(out, "data.yaml"), "w", encoding="utf-8") as f:
        f.write(f"path: {out.replace(os.sep, '/')}\n"
                "train: images/train\nval: images/val\ntest: images/test\n"
                "nc: 1\nnames: ['person']\n")
    with open(os.path.join(out, "split_cameras.csv"), "w", encoding="utf-8-sig", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["camera", "split", "images", "boxes", "aihub_split"])
        for cam in sorted(assign, key=lambda c: (assign[c], c)):
            wr.writerow([cam, assign[cam], cam_imgs[cam], cam_boxes[cam], "+".join(sorted(cam_aihub[cam]))])
    with open(os.path.join(out, "report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(rep) + "\n")
    print(f"\n완료: {out}")


if __name__ == "__main__":
    main()
