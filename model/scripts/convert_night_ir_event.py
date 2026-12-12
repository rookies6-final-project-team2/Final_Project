"""
AI Hub '야간 사건 사고 대응을 위한 IR 열화상 데이터셋' (사건사고데이터이미지)
→ YOLO 사람 단일 클래스 데이터셋 변환 (쓰러짐 프레임 보강용, v4 후보)

규칙
  1) 원본은 건드리지 않는다. 라벨·원천 모두 zip에서 바로 읽고, 고른 이미지만 출력 폴더에 꺼낸다.
  2) camera_type == "IR" 인 이미지만 쓴다 (열화상 THERM 제외).
  3) 지점 이름이 --site-prefix(기본 R)로 시작하는 장면만, --exclude-events(기본 오토바이주행) 이벤트는 뺀다.
  4) 탑승자 처리 (c안): 탑승자(○○탄사람) 박스가 하나라도 있으면 이미지째 제외한다.
     탈것 단독 박스(자전거·킥보드·오토바이)는 라벨에서 빼고 이미지는 쓴다. 사람 0명 이미지는 쓰지 않는다
     (--stride-background 를 주면 탈것만 있는 프레임을 그 간격으로 배경 이미지로 넣는다).
  5) 원본은 15fps로 모든 프레임이 라벨돼 있어, 영상마다 (image_id - 1) % k == 0 인 프레임만 쓴다.
     k는 sub_event별: 쓰러짐 --stride-fall, 전조·후조 --stride-prepost, 그 밖 --stride-other.
  6) 분할은 --split-file(지점 → split)을 그대로 쓴다. 표에 없는 지점이 있으면 멈춘다.
     AI Hub의 Training/Validation 구분은 쓰지 않는다.

장면 폴더 이름: <event_id>_IR_<지점>_<카메라>_<날짜>_<시>  (예: 10_IR_R00003_2_20210918_04)

출력
  <out>/images/{train,val,test}/*.jpg
  <out>/labels/{train,val,test}/*.txt   (class 0, 정규화 cx cy w h, 배경 이미지는 빈 파일)
  <out>/data.yaml
  <out>/splits/{train,val,test}.txt     split별 이미지 파일 이름
  <out>/meta.csv                        파일·split·지점·카메라·이벤트·sub_event·종류·사람 수
  <out>/report.txt                      필터링·선택 통계

사용 예 (Git Bash, model/ 폴더에서)
  py -3.11 scripts/convert_night_ir_event.py --src "C:/Object Detection/Data/Night" --out C:/night_ir_event \
    --split-file splits/night_event/split_sites.csv --dry-run
"""
import argparse
import csv
import json
import os
import shutil
import sys
import threading
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from convert_night_ir_person import IMG_EXTS, PERSON, _zip_name, to_yolo  # noqa: E402

LABEL_ZIPS = [("1.Training", f"1.Training/라벨링데이터/TL_사건사고데이터이미지_{i}.zip") for i in range(3)] + \
             [("2.Validation", "2.Validation/라벨링데이터/VL_사건사고데이터이미지.zip")]
SRC_ZIPS = [f"1.Training/원천데이터/TS_사건사고데이터이미지_{i}.zip" for i in range(3)] + \
           ["2.Validation/원천데이터/VS_사건사고데이터이미지.zip"]
RIDER_SUFFIX = "탄사람"
SPLITS = ("train", "val", "test")
KINDS = ("fall", "prepost", "other", "background")


def stem_of(name):
    return os.path.splitext(os.path.basename(name.replace("\\", "/").rstrip("/")))[0]


def parse_scene(scene):
    """'10_IR_R00003_2_20210918_04' → ('R00003', 'R00003_2'). 형식이 다르면 (None, None)."""
    toks = scene.split("_")
    if len(toks) < 4 or toks[1] != "IR":
        return None, None
    return toks[2], f"{toks[2]}_{toks[3]}"


def kind_of(sub_event):
    if sub_event == "쓰러짐":
        return "fall"
    if sub_event in ("전조", "후조"):
        return "prepost"
    return "other"


def read_labels(src, args, assign):
    """라벨 zip을 모두 읽어 고른 이미지 목록과 통계를 돌려준다."""
    st = Counter()
    unknown_sites = Counter()
    sel = []  # dict(stem, split, site, cam, event, sub_event, kind, lines, n_person)
    strides = {"fall": args.stride_fall, "prepost": args.stride_prepost,
               "other": args.stride_other, "background": args.stride_background}
    pool = Counter()  # (split, kind) 고르기 전 후보 수
    for aihub, rel in LABEL_ZIPS:
        zp = os.path.join(src, rel)
        if not os.path.exists(zp):
            sys.exit(f"라벨 zip 없음: {zp}")
        with zipfile.ZipFile(zp) as z:
            for info in z.infolist():
                if not info.filename.lower().endswith(".json"):
                    continue
                st["json"] += 1
                name = _zip_name(info)
                try:
                    d = json.loads(z.read(info).decode("utf-8-sig"))
                except Exception:
                    st["json_error"] += 1
                    continue
                img = d.get("image", {})
                if str(img.get("camera_type", "")).upper() != "IR":
                    st["not_ir"] += 1
                    continue
                st["ir"] += 1
                parts = name.split("/")
                scene = parts[-3] if len(parts) >= 3 else ""
                site, cam = parse_scene(scene)
                if site is None:
                    st["bad_scene"] += 1
                    continue
                if not site.startswith(args.site_prefix):
                    st["other_site"] += 1
                    continue
                event = img.get("event_name", "")
                if event in args.exclude_events:
                    st["excluded_event"] += 1
                    continue
                st["candidate"] += 1
                ann = d.get("annotation") or []
                names = [a.get("property", {}).get("name", "") for a in ann]
                if any(n.endswith(RIDER_SUFFIX) for n in names):
                    st["excluded_rider"] += 1
                    continue
                persons = [a for a, n in zip(ann, names) if n == PERSON]
                if len(persons) < len(ann):
                    st["vehicle_box_dropped_images"] += 1
                sub = img.get("sub_event_name", "")
                kind = kind_of(sub) if persons else "background"
                if site not in assign:
                    unknown_sites[site] += 1
                    continue
                split = assign[site]
                pool[(split, kind)] += 1
                k = strides[kind]
                if k <= 0:
                    st[f"skip_{kind}"] += 1
                    continue
                try:
                    iid = int(img.get("image_id"))
                except (TypeError, ValueError):
                    st["bad_image_id"] += 1
                    continue
                if (iid - 1) % k != 0:
                    continue
                size = img.get("size", {})
                w, h = size.get("width"), size.get("height")
                lines = to_yolo(persons, w, h) if persons else []
                if persons and not lines:
                    st["bad_box_only"] += 1
                    continue
                sel.append(dict(stem=stem_of(name), split=split, site=site, cam=cam, event=event,
                                sub_event=sub, kind=kind, lines=lines, n_person=len(lines), aihub=aihub))
    return sel, st, unknown_sites, pool


def index_sources(src):
    idx = {}
    for rel in SRC_ZIPS:
        zp = os.path.join(src, rel)
        if not os.path.exists(zp):
            sys.exit(f"원천 zip 없음: {zp}")
        with zipfile.ZipFile(zp) as z:
            for info in z.infolist():
                nm = _zip_name(info)
                if nm.lower().endswith(IMG_EXTS):
                    idx.setdefault(stem_of(nm), (zp, info.filename, os.path.basename(nm.replace("\\", "/"))))
    return idx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="Night 폴더 (1.Training, 2.Validation 이 있는 곳)")
    ap.add_argument("--out", required=True, help="출력 폴더 (원본 밖)")
    ap.add_argument("--split-file", required=True, help="지점 → split 표 (splits/night_event/split_sites.csv)")
    ap.add_argument("--site-prefix", default="R")
    ap.add_argument("--exclude-events", default="오토바이주행", help="쉼표로 구분")
    ap.add_argument("--stride-fall", type=int, default=3)
    ap.add_argument("--stride-prepost", type=int, default=5)
    ap.add_argument("--stride-other", type=int, default=15)
    ap.add_argument("--stride-background", type=int, default=0, help="탈것만 있는 프레임을 배경으로 넣을 간격 (0: 넣지 않음)")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    args.exclude_events = {e.strip() for e in args.exclude_events.split(",") if e.strip()}

    src, out = os.path.abspath(args.src), os.path.abspath(args.out)
    if out == src or out.startswith(src + os.sep):
        sys.exit("출력 폴더를 원본(--src) 밖에 지정하세요.")
    with open(args.split_file, encoding="utf-8-sig") as f:
        assign = {r["site"]: r["split"] for r in csv.DictReader(f)}

    print("라벨 읽는 중...")
    sel, st, unknown, pool = read_labels(src, args, assign)
    if unknown:
        sys.exit("--split-file 에 없는 지점: " + ", ".join(f"{s}({n})" for s, n in sorted(unknown.items())))

    print("원천 zip 색인 중...")
    idx = index_sources(src)
    missing = [s for s in sel if s["stem"] not in idx]
    sel = [s for s in sel if s["stem"] in idx]

    cnt = Counter((s["split"], s["kind"]) for s in sel)
    boxes = Counter()
    for s in sel:
        boxes[s["split"]] += s["n_person"]
    pure = Counter(s["split"] for s in sel if s["kind"] == "fall" and s["event"] == "쓰러짐")
    site_fall = Counter((s["split"], s["site"]) for s in sel if s["kind"] == "fall")
    site_pure = Counter((s["split"], s["site"]) for s in sel if s["kind"] == "fall" and s["event"] == "쓰러짐")

    rep = [
        "== 필터링 ==",
        f"라벨 JSON            {st['json']:,} (오류 {st['json_error']})",
        f"  비IR               {st['not_ir']:,}",
        f"  IR                 {st['ir']:,}",
        f"    장면 이름 형식 다름 {st['bad_scene']:,}",
        f"    {args.site_prefix} 외 지점        {st['other_site']:,}",
        f"    제외 이벤트({','.join(sorted(args.exclude_events))}) {st['excluded_event']:,}",
        f"    후보               {st['candidate']:,}",
        f"      탑승자 포함 제외   {st['excluded_rider']:,}",
        f"      탈것 박스를 뺀 이미지 {st['vehicle_box_dropped_images']:,}",
        f"      박스 오류          {st['bad_box_only']:,}",
        f"      원천 이미지 없음    {len(missing):,}" + (f" (예: {missing[0]['stem']})" if missing else ""),
        "",
        f"== 고르기 전 후보 (split × 종류) ==",
        *[f"{sp}: " + ", ".join(f"{k} {pool[(sp, k)]:,}" for k in KINDS) for sp in SPLITS],
        "",
        f"== 고른 이미지 (간격 fall {args.stride_fall}, prepost {args.stride_prepost}, "
        f"other {args.stride_other}, background {args.stride_background}) ==",
        *[f"{sp}: 이미지 {sum(cnt[(sp, k)] for k in KINDS):,}, 사람 박스 {boxes[sp]:,} | "
          + ", ".join(f"{k} {cnt[(sp, k)]:,}" for k in KINDS) + f" | 순수 쓰러짐 이벤트 {pure[sp]:,}"
          for sp in SPLITS],
        "",
        "== 지점별 쓰러짐 프레임 (고른 뒤, 그중 순수 쓰러짐 이벤트) ==",
        *[f"{sp} {site}: {n:,} ({site_pure[(sp, site)]:,})" for (sp, site), n in sorted(site_fall.items())],
    ]
    print("\n".join(rep))
    if args.dry_run:
        print("\n[dry-run] 파일을 만들지 않았습니다.")
        return

    for sp in SPLITS:
        os.makedirs(os.path.join(out, "images", sp), exist_ok=True)
        os.makedirs(os.path.join(out, "labels", sp), exist_ok=True)
    tl = threading.local()

    def zopen(zp):
        cache = getattr(tl, "z", None)
        if cache is None:
            cache = tl.z = {}
        if zp not in cache:
            cache[zp] = zipfile.ZipFile(zp)
        return cache[zp]

    failed, lock = [], threading.Lock()

    def put(s):
        zp, member, fname = idx[s["stem"]]
        dst = os.path.join(out, "images", s["split"], fname)
        lab = os.path.join(out, "labels", s["split"], os.path.splitext(fname)[0] + ".txt")
        try:
            z = zopen(zp)
            info = z.getinfo(member)
            if not os.path.exists(dst) or os.path.getsize(dst) != info.file_size:
                tmp = dst + ".part"
                with z.open(member) as fi, open(tmp, "wb") as fo:
                    shutil.copyfileobj(fi, fo, 1 << 20)
                os.replace(tmp, dst)
            with open(lab, "w", encoding="utf-8") as f:
                f.write("\n".join(s["lines"]) + ("\n" if s["lines"] else ""))
            s["file"] = fname
        except Exception as e:
            with lock:
                failed.append((s["stem"], s["split"], f"{type(e).__name__}: {e}"))

    sel.sort(key=lambda s: s["stem"])
    done = 0
    with ThreadPoolExecutor(args.workers) as ex:
        for _ in ex.map(put, sel, chunksize=64):
            done += 1
            if done % 5000 == 0:
                print(f"  저장 {done:,}/{len(sel):,}", flush=True)
    ok = [s for s in sel if "file" in s]
    if failed:
        with open(os.path.join(out, "failed_images.csv"), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["stem", "split", "error"])
            w.writerows(failed)
        rep.append(f"꺼내기 실패: {len(failed):,}장 (failed_images.csv)")
        print(f"[경고] 꺼내기 실패 {len(failed):,}장")

    os.makedirs(os.path.join(out, "splits"), exist_ok=True)
    for sp in SPLITS:
        with open(os.path.join(out, "splits", f"{sp}.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(sorted(s["file"] for s in ok if s["split"] == sp)) + "\n")
    with open(os.path.join(out, "meta.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["file", "split", "site", "camera", "event", "sub_event", "kind", "n_person", "aihub_split"])
        for s in sorted(ok, key=lambda s: (s["split"], s["file"])):
            w.writerow([s["file"], s["split"], s["site"], s["cam"], s["event"], s["sub_event"], s["kind"],
                        s["n_person"], s["aihub"]])
    with open(os.path.join(out, "data.yaml"), "w", encoding="utf-8") as f:
        f.write(f"path: {out.replace(os.sep, '/')}\n"
                "train: images/train\nval: images/val\ntest: images/test\n"
                "nc: 1\nnames: ['person']\n")
    with open(os.path.join(out, "report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(rep) + "\n")
    print(f"\n완료: {out} ({len(ok):,}장)")


if __name__ == "__main__":
    main()
