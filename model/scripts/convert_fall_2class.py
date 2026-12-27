"""
쓰러짐 2클래스(person / fall) 학습 데이터셋 만들기 (WBS 4.9)

두 원본을 YOLO 2클래스(0 person, 1 fall)로 바꿔 한 폴더에 모은다. 주간·야간 사람 데이터셋(1클래스)은
그대로 class 0 이라 학습할 때 data.yaml 에서 함께 묶으면 된다.

fall 의 정의: 몸이 바닥에 닿은 뒤의 자세. 넘어지는 도중의 프레임은 어느 클래스에도 넣지 않는다.

A. AI Hub '야간 사건 사고 대응을 위한 IR 열화상 데이터셋' (사건사고데이터이미지)
   - IR, R 지점만. 탑승자(○○탄사람) 박스가 있는 이미지는 빼고 탈것 박스는 라벨에서 뺀다 (convert_night_ir_event.py 와 같음).
   - '쓰러짐' 이벤트: 전조 → person. 쓰러짐 → fall. 단 영상마다 쓰러짐 구간의 처음 --fall-skip 프레임(기본 8, 약 0.5초)은
     넘어지는 도중이라 뺀다. 쓰러짐 프레임에 사람이 2명 이상이면 누가 쓰러졌는지 몰라 뺀다(현재 원본에는 없음).
   - 쓰러짐 구간이 있는 다른 이벤트(낙차·행인 넘어짐·충돌 등): 사람이 여러 명이라 쓰러진 사람을 알 수 없어 전조만 person 으로 쓴다.
   - 그 밖의 이벤트(군집·배회·침입·주행 등): 모든 프레임 person.
   - 분할은 --split-file(지점 → split, v4 와 같은 splits/night_event/split_sites.csv)을 그대로 쓴다.
B. CAUCAFall (Mendeley Data, CC BY 4.0, 출연자 10명 × 동작 10가지, 프레임마다 YOLO 박스와 0 nofall / 1 fall)
   - 원래 라벨을 쓰되, 라벨이 바뀌는 프레임 앞뒤 --cauca-margin 프레임(기본 5, 0.25초)은 뺀다.
   - 일상동작(걷기·뛰기·물건 줍기·앉기·무릎 꿇기)은 모두 person. 걷기·뛰기는 --cauca-stride-easy 간격으로 적게 넣는다.
   - 분할은 --cauca-split-file(출연자 → split, splits/fall_2class/caucafall_subjects.csv).

출력
  <out>/images/{train,val,test}/*   (사건사고 .jpg, CAUCAFall 은 cauca_ 접두사 .png)
  <out>/labels/{train,val,test}/*.txt   (class 0 person / 1 fall, 정규화 cx cy w h)
  <out>/data.yaml  (nc: 2)
  <out>/splits/{train,val,test}.txt
  <out>/meta.csv   파일·split·출처·지점/출연자·이벤트/동작·sub_event·종류·박스 수·fall 박스 수
  <out>/report.txt 필터링·선택 통계

사용 예 (Git Bash, model/ 폴더에서)
  py -3.11 scripts/convert_fall_2class.py --src "C:/Object Detection/Data/Night" \
    --split-file splits/night_event/split_sites.csv \
    --cauca-zip "C:/Users/<me>/Downloads/Dataset CAUCAFall.zip" \
    --cauca-split-file splits/fall_2class/caucafall_subjects.csv \
    --out C:/fall_2class --dry-run
"""
import argparse
import csv
import json
import os
import re
import shutil
import sys
import threading
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from convert_night_ir_person import PERSON, _zip_name, to_yolo  # noqa: E402
from convert_night_ir_event import (LABEL_ZIPS, RIDER_SUFFIX, SPLITS, index_sources,  # noqa: E402
                                    parse_scene, stem_of)

FALL_EVENT = "쓰러짐"
FALL_SUB = "쓰러짐"
PRE_SUB = "전조"
CAUCA_FALL_PREFIX = "Fall "
CAUCA_EASY = ("Walk", "Hop")
KINDS = ("fall", "pre", "other", "background", "cauca_fall_video", "cauca_adl")


def with_class(lines, cls):
    return [f"{cls} " + ln.split(" ", 1)[1] for ln in lines]


# ---------------------------------------------------------------- A. 사건사고
def read_event_records(src, args, assign):
    """라벨 zip을 읽어 프레임 기록을 모은다 (고르기 전)."""
    st = Counter()
    recs = []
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
                    continue
                parts = name.split("/")
                scene = parts[-3] if len(parts) >= 3 else ""
                video = parts[-2] if len(parts) >= 2 else ""
                site, cam = parse_scene(scene)
                if site is None or not site.startswith(args.site_prefix):
                    continue
                event = img.get("event_name", "")
                if event in args.exclude_events:
                    st["excluded_event"] += 1
                    continue
                ann = d.get("annotation") or []
                names = [a.get("property", {}).get("name", "") for a in ann]
                if any(n.endswith(RIDER_SUFFIX) for n in names):
                    st["excluded_rider"] += 1
                    continue
                if site not in assign:
                    sys.exit(f"--split-file 에 없는 지점: {site}")
                try:
                    iid = int(img.get("image_id"))
                except (TypeError, ValueError):
                    st["bad_image_id"] += 1
                    continue
                persons = [a for a, n in zip(ann, names) if n == PERSON]
                size = img.get("size", {})
                lines = to_yolo(persons, size.get("width"), size.get("height")) if persons else []
                if persons and not lines:
                    st["bad_box_only"] += 1
                    continue
                st["candidate"] += 1
                recs.append(dict(stem=stem_of(name), split=assign[site], site=site, cam=cam, video=(scene, video),
                                 iid=iid, event=event, sub_event=img.get("sub_event_name", ""), lines=lines))
    return recs, st


def select_event(recs, args):
    """종류를 정하고 간격대로 고른다."""
    st = Counter()
    events_with_fall = {r["event"] for r in recs if r["sub_event"] == FALL_SUB}
    first_fall = {}
    for r in recs:
        if r["event"] == FALL_EVENT and r["sub_event"] == FALL_SUB:
            v = r["video"]
            first_fall[v] = min(first_fall.get(v, r["iid"]), r["iid"])
    strides = {"fall": args.stride_fall, "pre": args.stride_pre, "other": args.stride_other,
               "background": args.stride_background}
    pool = Counter()
    sel = []
    for r in recs:
        if not r["lines"]:
            kind, cls = "background", 0
        elif r["event"] == FALL_EVENT:
            if r["sub_event"] == FALL_SUB:
                if r["iid"] - first_fall[r["video"]] < args.fall_skip:
                    st["drop_fall_onset"] += 1
                    continue
                if len(r["lines"]) != 1:
                    st["drop_fall_multi_person"] += 1
                    continue
                kind, cls = "fall", 1
            else:
                kind, cls = "pre", 0
        elif r["event"] in events_with_fall:
            if r["sub_event"] != PRE_SUB:
                st["drop_fall_like_event"] += 1
                continue
            kind, cls = "pre", 0
        else:
            kind, cls = "other", 0
        pool[(r["split"], kind)] += 1
        k = strides[kind]
        if k <= 0 or (r["iid"] - 1) % k != 0:
            continue
        sel.append(dict(stem=r["stem"], split=r["split"], source="event", group=r["site"], cam=r["cam"],
                        activity=r["event"], sub_event=r["sub_event"], kind=kind,
                        lines=with_class(r["lines"], cls)))
    return sel, st, pool, sorted(events_with_fall)


# ---------------------------------------------------------------- B. CAUCAFall
CAUCA_RE = re.compile(r"(?:^|/)Subject\.(\d+)/([^/]+)/([^/]+)\.(txt|png)$", re.I)


def read_cauca(zp, args, assign):
    st = Counter()
    frames = defaultdict(dict)  # (subject, activity) -> {stem: {"txt": member, "png": member}}
    with zipfile.ZipFile(zp) as z:
        for info in z.infolist():
            m = CAUCA_RE.search(info.filename.replace("\\", "/"))
            if not m or m.group(3).lower().startswith("classes"):
                continue
            frames[(int(m.group(1)), m.group(2))].setdefault(m.group(3), {})[m.group(4).lower()] = info.filename
        sel, pool = [], Counter()
        for (subj, act), items in sorted(frames.items()):
            split = assign.get(subj)
            if split is None:
                sys.exit(f"--cauca-split-file 에 없는 출연자: {subj}")
            seq = []
            for stem, v in items.items():
                if "txt" not in v or "png" not in v:
                    st["cauca_unpaired"] += 1
                    continue
                num = int(re.findall(r"\d+", stem)[-1])
                rows = [ln.split() for ln in z.read(v["txt"]).decode("utf-8", "replace").splitlines() if ln.strip()]
                rows = [r for r in rows if len(r) == 5 and r[0] in ("0", "1")]
                seq.append((num, stem, v, rows))
            seq.sort()
            labels = [max((int(r[0]) for r in rows), default=-1) for _, _, _, rows in seq]
            change = [i for i in range(1, len(seq)) if labels[i] != labels[i - 1] and labels[i] >= 0 and labels[i - 1] >= 0]
            is_fall_video = act.startswith(CAUCA_FALL_PREFIX)
            stride = args.cauca_stride_easy if act in CAUCA_EASY else args.cauca_stride
            for i, (num, stem, v, rows) in enumerate(seq):
                if not rows:
                    st["cauca_empty"] += 1
                    continue
                if any(abs(i - c) <= args.cauca_margin for c in change):
                    st["cauca_drop_transition"] += 1
                    continue
                kind = "cauca_fall_video" if is_fall_video else "cauca_adl"
                if not is_fall_video and any(r[0] == "1" for r in rows):
                    st["cauca_adl_with_fall_label"] += 1  # 일상동작에 fall 이 있으면 원래 라벨을 따르되 센다
                pool[(split, kind)] += 1
                if i % stride != 0:
                    continue
                slug = re.sub(r"[^A-Za-z0-9]+", "-", act).strip("-").lower()
                fname = f"cauca_s{subj:02d}_{slug}_{num:05d}.png"
                sel.append(dict(stem=fname, split=split, source="cauca", group=f"S{subj:02d}", cam="",
                                activity=act, sub_event="", kind=kind,
                                lines=[" ".join(r) for r in rows], member=(zp, v["png"], fname)))
    return sel, st, pool


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", help="Night 폴더 (1.Training, 2.Validation 이 있는 곳). 없으면 사건사고를 건너뜀")
    ap.add_argument("--split-file", help="사건사고 지점 → split 표 (splits/night_event/split_sites.csv)")
    ap.add_argument("--cauca-zip", help="'Dataset CAUCAFall.zip'. 없으면 CAUCAFall 을 건너뜀")
    ap.add_argument("--cauca-split-file", help="CAUCAFall 출연자 → split 표 (splits/fall_2class/caucafall_subjects.csv)")
    ap.add_argument("--out", required=True, help="출력 폴더 (원본 밖)")
    ap.add_argument("--site-prefix", default="R")
    ap.add_argument("--exclude-events", default="오토바이주행", help="쉼표로 구분")
    ap.add_argument("--fall-skip", type=int, default=8, help="사건사고 쓰러짐 구간 앞에서 뺄 프레임 수 (15fps)")
    ap.add_argument("--stride-fall", type=int, default=3)
    ap.add_argument("--stride-pre", type=int, default=5)
    ap.add_argument("--stride-other", type=int, default=15)
    ap.add_argument("--stride-background", type=int, default=0)
    ap.add_argument("--cauca-margin", type=int, default=5, help="CAUCAFall 라벨이 바뀌는 프레임 앞뒤로 뺄 프레임 수 (20fps)")
    ap.add_argument("--cauca-stride", type=int, default=2)
    ap.add_argument("--cauca-stride-easy", type=int, default=6, help="걷기·뛰기 간격")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    args.exclude_events = {e.strip() for e in args.exclude_events.split(",") if e.strip()}
    if not args.src and not args.cauca_zip:
        sys.exit("--src 나 --cauca-zip 중 하나는 있어야 합니다.")
    out = os.path.abspath(args.out)

    sel, rep, idx = [], [], {}
    if args.src:
        src = os.path.abspath(args.src)
        if out == src or out.startswith(src + os.sep):
            sys.exit("출력 폴더를 원본(--src) 밖에 지정하세요.")
        if not args.split_file:
            sys.exit("--src 를 쓰면 --split-file 이 필요합니다.")
        with open(args.split_file, encoding="utf-8-sig") as f:
            assign = {r["site"]: r["split"] for r in csv.DictReader(f)}
        print("사건사고 라벨 읽는 중...")
        recs, st = read_event_records(src, args, assign)
        ev, st2, pool, ewf = select_event(recs, args)
        print("사건사고 원천 zip 색인 중...")
        idx = index_sources(src)
        missing = [s for s in ev if s["stem"] not in idx]
        ev = [s for s in ev if s["stem"] in idx]
        sel += ev
        rep += ["== A. 사건사고 ==",
                f"라벨 JSON {st['json']:,} (오류 {st['json_error']}), 후보 프레임 {st['candidate']:,}",
                f"  제외 이벤트 {st['excluded_event']:,}, 탑승자 포함 {st['excluded_rider']:,}, 박스 오류 {st['bad_box_only']:,}",
                f"  쓰러짐 시작 {args.fall_skip}프레임 제외 {st2['drop_fall_onset']:,}, 쓰러짐인데 여러 명 {st2['drop_fall_multi_person']:,}",
                f"  쓰러짐이 섞인 다른 이벤트의 전조 외 구간 제외 {st2['drop_fall_like_event']:,} ({', '.join(e for e in ewf if e != FALL_EVENT)})",
                f"  원천 이미지 없음 {len(missing):,}",
                "고르기 전 (split × 종류): " + " | ".join(
                    f"{sp} " + ", ".join(f"{k} {pool[(sp, k)]:,}" for k in ('fall', 'pre', 'other', 'background'))
                    for sp in SPLITS),
                f"간격: fall {args.stride_fall}, pre {args.stride_pre}, other {args.stride_other}, background {args.stride_background}",
                ""]
    if args.cauca_zip:
        if not args.cauca_split_file:
            sys.exit("--cauca-zip 을 쓰면 --cauca-split-file 이 필요합니다.")
        with open(args.cauca_split_file, encoding="utf-8-sig") as f:
            cassign = {int(r["subject"]): r["split"] for r in csv.DictReader(f)}
        print("CAUCAFall 읽는 중...")
        ca, cst, cpool = read_cauca(os.path.abspath(args.cauca_zip), args, cassign)
        sel += ca
        rep += ["== B. CAUCAFall ==",
                f"라벨이 바뀌는 프레임 앞뒤 {args.cauca_margin}프레임 제외 {cst['cauca_drop_transition']:,}, "
                f"박스 없는 프레임 {cst['cauca_empty']:,}, 짝 없는 파일 {cst['cauca_unpaired']:,}, "
                f"일상동작인데 fall 라벨 {cst['cauca_adl_with_fall_label']:,}",
                "고르기 전 (split × 종류): " + " | ".join(
                    f"{sp} " + ", ".join(f"{k} {cpool[(sp, k)]:,}" for k in ('cauca_fall_video', 'cauca_adl'))
                    for sp in SPLITS),
                f"간격: {args.cauca_stride} (걷기·뛰기 {args.cauca_stride_easy})",
                ""]

    img = Counter((s["split"], s["source"]) for s in sel)
    box = Counter()
    for s in sel:
        for ln in s["lines"]:
            box[(s["split"], ln.split(" ", 1)[0])] += 1
    rep += ["== 고른 결과 ==",
            *[f"{sp}: 이미지 사건사고 {img[(sp, 'event')]:,} + CAUCAFall {img[(sp, 'cauca')]:,} | "
              f"박스 person {box[(sp, '0')]:,}, fall {box[(sp, '1')]:,}" for sp in SPLITS]]
    kinds = Counter((s["split"], s["kind"]) for s in sel)
    rep += ["종류별 이미지: " + " | ".join(f"{sp} " + ", ".join(f"{k} {kinds[(sp, k)]:,}" for k in KINDS if kinds[(sp, k)])
                                     for sp in SPLITS)]
    print("\n" + "\n".join(rep))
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
        zp, member, fname = s["member"] if s["source"] == "cauca" else idx[s["stem"]]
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
        w.writerow(["file", "split", "source", "group", "camera", "activity", "sub_event", "kind", "n_box", "n_fall"])
        for s in sorted(ok, key=lambda s: (s["split"], s["file"])):
            w.writerow([s["file"], s["split"], s["source"], s["group"], s["cam"], s["activity"], s["sub_event"],
                        s["kind"], len(s["lines"]), sum(ln.startswith("1 ") for ln in s["lines"])])
    with open(os.path.join(out, "data.yaml"), "w", encoding="utf-8") as f:
        f.write(f"path: {out.replace(os.sep, '/')}\n"
                "train: images/train\nval: images/val\ntest: images/test\n"
                "nc: 2\nnames: ['person', 'fall']\n")
    with open(os.path.join(out, "report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(rep) + "\n")
    print(f"\n완료: {out} ({len(ok):,}장)")


if __name__ == "__main__":
    main()
