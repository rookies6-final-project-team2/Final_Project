"""주간 데이터셋(AI Hub 유동 인구 분석을 위한 CCTV 영상, dataSetSn=489) → YOLO 형식 변환.

두 단계로 나눠 실행한다.
  1) plan    : 라벨 zip만 읽어 뽑을 프레임과 train/val/test 분할을 정한다 (영상 안 읽음, 1~2분)
  2) extract : 원천 zip에서 영상을 하나씩 임시 폴더로 꺼내 해당 프레임만 저장하고 지운다 (재실행하면 이어서 함)

결정 사항(12/07~12/08)
  - 사람(person)만 사용, 탑승자·차량(objects)은 쓰지 않음
  - 시간대: 오전(9~12)·오후(12~16)만
  - 화면에 보이는 사람이 모두 라벨된 프레임만 사용 (cam_in~cam_out 안인데 박스가 없는 사람이 있으면 제외)
  - 사람이 없는 배경 프레임은 split마다 전체의 약 10%
  - 분할은 구(district) 단위: 같은 카메라가 train과 평가에 같이 들어가지 않게 함

사용 예 (Windows, 학습용 conda 환경)
  python prepare_day_cctv.py plan    --root "C:\\Object Detection\\Data\\Morning\\154.유동 인구 분석을 위한 CCTV 영상 데이터\\01.데이터" --out D:\\data\\day_cctv
  python prepare_day_cctv.py extract --root "...\\01.데이터" --out D:\\data\\day_cctv --limit-clips 3   (먼저 3개만 시험)
  python prepare_day_cctv.py extract --root "...\\01.데이터" --out D:\\data\\day_cctv
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import random
import shutil
import sys
import time
import unicodedata
import zipfile
from pathlib import Path

LABEL_FPS = 3  # 라벨 JSON의 video.fps (모든 클립 3)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("step", choices=["plan", "extract"])
    p.add_argument("--root", required=True, help="01.데이터 폴더 (1.Training, 2.Validation이 있는 곳)")
    p.add_argument("--out", required=True, help="출력 폴더 (D: 드라이브 권장)")
    p.add_argument("--tmp", default=None, help="영상 임시 폴더 (기본: <out>/_tmp)")
    p.add_argument("--step-sec", type=float, default=5.0, help="몇 초마다 1장 뽑을지 (기본 5초)")
    p.add_argument("--bg-ratio", type=float, default=0.10, help="split마다 배경(사람 없음) 프레임 비율")
    p.add_argument("--hours", default="9-16", help="사용할 촬영 시각 범위(시작 이상, 끝 미만). 오전(9~12)+오후(12~16)")
    p.add_argument("--val", default="ye-ma", help="val로 쓸 구 (쉼표로 여러 개)")
    p.add_argument("--test", default="do-sa", help="test로 쓸 구 (쉼표로 여러 개)")
    p.add_argument("--min-box", type=float, default=4.0, help="이보다 작은 박스(px)는 라벨에서 뺌")
    p.add_argument("--jpg-quality", type=int, default=95)
    p.add_argument("--limit-clips", type=int, default=0, help="extract 시험용: 클립 수 제한")
    p.add_argument("--seed", type=int, default=0)
    return p.parse_args()


# ---------------------------------------------------------------- 공통

def nfc(s: str) -> str:
    # Windows 폴더·zip 안 이름이 자모 분리형(NFD)일 수 있어 비교 전에 맞춤
    return unicodedata.normalize("NFC", s)


def zname(info: zipfile.ZipInfo) -> str:
    """zip 안 이름. 이 데이터셋 zip은 UTF-8 표시 없이 CP949로 저장돼 있어 Windows Python에서는 깨져 보임"""
    if not info.flag_bits & 0x800:
        for enc in ("cp949", "utf-8"):
            try:
                return nfc(info.orig_filename.encode("cp437").decode(enc))
            except (UnicodeEncodeError, UnicodeDecodeError):
                pass
    return nfc(info.filename)


def resolve(path: str) -> Path:
    """입력한 경로와 실제 폴더 이름의 한글 정규화 방식(NFC/NFD)이 달라도 찾아감"""
    p = Path(path)
    cur = Path(p.anchor) if p.anchor else Path(".")
    for part in p.parts[len(p.anchor and [p.anchor] or []):]:
        nxt = cur / part
        if not nxt.exists() and cur.is_dir():
            match = [c for c in cur.iterdir() if nfc(c.name) == nfc(part)]
            if match:
                nxt = match[0]
        cur = nxt
    return cur


def find_zips(root: Path, kind: str) -> list[Path]:
    """root 아래에서 경로에 kind('라벨링데이터' 또는 '원천데이터')가 들어간 zip을 찾음"""
    found = [p for p in root.rglob("*") if p.suffix.lower() == ".zip" and kind in nfc(str(p.parent))]
    print(f"{kind} zip {len(found)}개 찾음 ({root})")
    return sorted(found, key=lambda p: nfc(str(p)))


# ---------------------------------------------------------------- plan

def clip_meta(name: str) -> dict:
    # 2021-09-07_11-24-00_tue_cloudy_out_do-sa_C0053-1
    parts = name.split("_")
    return {"date": parts[0], "time": parts[1], "weather": parts[3], "district": parts[5], "cam": parts[6]}


def plan(a: argparse.Namespace) -> None:
    root, out = resolve(a.root), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    h0, h1 = (int(x) for x in a.hours.split("-"))
    val = {s.strip() for s in a.val.split(",") if s.strip()}
    test = {s.strip() for s in a.test.split(",") if s.strip()}
    step = max(1, round(a.step_sec * LABEL_FPS))
    rng = random.Random(a.seed)

    clips, bad_box = [], 0
    stat = collections.Counter()
    if not root.exists():
        sys.exit(f"--root 폴더가 없습니다: {root}")
    for zp in find_zips(root, "라벨링데이터"):
        with zipfile.ZipFile(zp) as z:
            for info in z.infolist():
                fn = zname(info)
                if not fn.lower().endswith(".json"):
                    continue
                stat["json"] += 1
                if stat["json"] <= 2:
                    print("  예시 이름:", fn)
                try:  # 시간대는 폴더 이름(한글) 대신 파일 이름의 촬영 시각으로 고름
                    hour = int(Path(fn).stem.split("_")[1][:2])
                except (IndexError, ValueError):
                    stat["name_error"] += 1
                    continue
                if not (h0 <= hour < h1):
                    continue
                d = json.loads(z.read(info))
                v = d["video"]
                name = Path(fn).stem
                meta = clip_meta(name)
                W, H = v["resolution"][0], v["resolution"][1]
                total = v["total_frame"]
                boxes = collections.defaultdict(list)
                for ann in d["annotations"]:
                    x1, y1, x2, y2 = ann["bbox"]
                    if x2 <= x1 or y2 <= y1:
                        bad_box += 1
                        continue
                    boxes[ann["frame"]].append((ann["id"], x1, y1, x2, y2))
                active = collections.defaultdict(set)  # frame -> 보여야 하는 사람 id
                for c in d["categories"]:
                    if c.get("supercategory") != "person":
                        continue
                    for f in range(c["cam_in"], c["cam_out"] + 1):
                        active[f].add(c["id"])
                frames = []
                for f in range(0, total, step):
                    need = active.get(f, set())
                    have = {b[0] for b in boxes.get(f, [])}
                    if not need:
                        kind = "bg"
                    elif need <= have:
                        kind = "person"
                    else:
                        kind = "incomplete"
                    stat[kind] += 1
                    if kind != "incomplete":
                        frames.append({"f": f, "kind": kind, "boxes": [b[1:] for b in boxes.get(f, [])]})
                district = meta["district"]
                split = "test" if district in test else "val" if district in val else "train"
                clips.append({"name": name, "video": v["file_name"], "split": split, "W": W, "H": H,
                              "seg": fn.split("/")[0], **meta, "frames": frames})

    # 배경 프레임은 split마다 전체의 bg_ratio만 남김
    for split in ("train", "val", "test"):
        cs = [c for c in clips if c["split"] == split]
        n_person = sum(1 for c in cs for fr in c["frames"] if fr["kind"] == "person")
        bg = [(c, fr) for c in cs for fr in c["frames"] if fr["kind"] == "bg"]
        keep_n = int(n_person * a.bg_ratio / (1 - a.bg_ratio))
        keep = set(id(fr) for _, fr in rng.sample(bg, min(keep_n, len(bg))))
        for c in cs:
            c["frames"] = [fr for fr in c["frames"] if fr["kind"] == "person" or id(fr) in keep]

    (out / "plan.json").write_text(json.dumps({"args": vars(a), "clips": clips}, ensure_ascii=False), encoding="utf-8")

    print(f"라벨 JSON {stat['json']}개 중 촬영 시각 {h0}~{h1}시 클립 {len(clips)}개 (이름 해석 실패 {stat['name_error']}), {a.step_sec}초마다 1장(라벨 프레임 {step}칸 간격)")
    print(f"후보 프레임: 사람 있음·라벨 완전 {stat['person']}, 배경 {stat['bg']}, 라벨 누락으로 제외 {stat['incomplete']}")
    if bad_box:
        print(f"좌표가 뒤집힌 박스 {bad_box}개는 뺌")
    print(f"{'split':6} {'구':24} {'클립':>5} {'카메라':>5} {'사람 프레임':>10} {'배경':>6} {'박스':>8}")
    for split in ("train", "val", "test"):
        cs = [c for c in clips if c["split"] == split]
        nper = sum(1 for c in cs for fr in c["frames"] if fr["kind"] == "person")
        nbg = sum(1 for c in cs for fr in c["frames"] if fr["kind"] == "bg")
        nbox = sum(len(fr["boxes"]) for c in cs for fr in c["frames"])
        ds = ",".join(sorted({c["district"] for c in cs}))
        cams = len({(c["district"], c["cam"]) for c in cs})
        print(f"{split:6} {ds:24} {len(cs):>5} {cams:>5} {nper:>10} {nbg:>6} {nbox:>8}")
    print(f"plan 저장: {out / 'plan.json'}")


# ---------------------------------------------------------------- extract

def extract(a: argparse.Namespace) -> None:
    import cv2  # extract 단계에서만 필요

    root, out = resolve(a.root), Path(a.out)
    tmp = Path(a.tmp) if a.tmp else out / "_tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    p = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    # 영상은 라벨 JSON 파일 이름으로 짝을 맞춤 (video.file_name이 다른 날짜로 잘못 적힌 JSON이 1개 있음)
    clips = {nfc(c["name"]) + ".mp4": c for c in p["clips"]}
    done_path = out / "done.txt"
    done = set(done_path.read_text(encoding="utf-8").split()) if done_path.exists() else set()
    for split in ("train", "val", "test"):
        (out / "images" / split).mkdir(parents=True, exist_ok=True)
        (out / "labels" / split).mkdir(parents=True, exist_ok=True)
    man_path = out / "manifest.csv"
    new_man = not man_path.exists()
    man = open(man_path, "a", newline="", encoding="utf-8-sig")
    w = csv.writer(man)
    if new_man:
        w.writerow(["split", "image", "district", "cam", "seg", "clip", "label_frame", "video_frame", "kind", "boxes"])
    log = open(out / "extract_log.txt", "a", encoding="utf-8")

    n_clip = 0
    t0 = time.time()
    for zp in find_zips(root, "원천데이터"):
        with zipfile.ZipFile(zp) as z:
            members = [i for i in z.infolist() if i.filename.lower().endswith(".mp4")]
            for info in members:
                base = Path(zname(info)).name
                c = clips.get(base)
                if c is None or base in done:
                    continue
                if a.limit_clips and n_clip >= a.limit_clips:
                    break
                vid = tmp / f"clip_{n_clip}.mp4"  # 한글 경로를 OpenCV가 못 여는 경우를 피함
                with z.open(info) as src, open(vid, "wb") as dst:
                    shutil.copyfileobj(src, dst, 16 * 1024 * 1024)
                cap = cv2.VideoCapture(str(vid))
                vfps = cap.get(cv2.CAP_PROP_FPS) or LABEL_FPS
                vn = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
                vw, vh = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                dur = vn / vfps if vfps else 0
                if abs(dur - 180) > 3 or (vw, vh) != (c["W"], c["H"]):
                    log.write(f"[확인] {base}: fps={vfps:.2f} frames={vn} dur={dur:.1f}s size={vw}x{vh} (라벨 {c['W']}x{c['H']})\n")
                sx, sy = vw / c["W"], vh / c["H"]
                targets = {round(fr["f"] / LABEL_FPS * vfps): fr for fr in c["frames"]}
                last = max(targets) if targets else -1
                idx, saved = 0, 0
                while idx <= last:
                    if not cap.grab():
                        break
                    fr = targets.get(idx)
                    if fr is not None:
                        ok, img = cap.retrieve()
                        if ok:
                            stem = f"{c['district']}_{c['cam']}_{c['date']}_{c['time']}_{fr['f']:03d}"
                            ok2, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, a.jpg_quality])
                            (out / "images" / c["split"] / f"{stem}.jpg").write_bytes(buf.tobytes())
                            lines = []
                            for x1, y1, x2, y2 in fr["boxes"]:
                                x1, x2 = max(0, x1 * sx), min(vw, x2 * sx)
                                y1, y2 = max(0, y1 * sy), min(vh, y2 * sy)
                                if x2 - x1 < a.min_box or y2 - y1 < a.min_box:
                                    continue
                                lines.append(f"0 {(x1 + x2) / 2 / vw:.6f} {(y1 + y2) / 2 / vh:.6f} "
                                             f"{(x2 - x1) / vw:.6f} {(y2 - y1) / vh:.6f}")
                            (out / "labels" / c["split"] / f"{stem}.txt").write_text("\n".join(lines), encoding="utf-8")
                            w.writerow([c["split"], f"{stem}.jpg", c["district"], c["cam"], c["seg"], c["name"],
                                        fr["f"], idx, fr["kind"], len(lines)])
                            saved += 1
                    idx += 1
                cap.release()
                vid.unlink(missing_ok=True)
                if saved < len(targets):
                    log.write(f"[누락] {base}: {saved}/{len(targets)}장 저장\n")
                with open(done_path, "a", encoding="utf-8") as f:
                    f.write(base + "\n")
                done.add(base)
                man.flush(); log.flush()
                n_clip += 1
                el = time.time() - t0
                print(f"[{len(done)}/{len(clips)}] {base} {saved}장 ({el / n_clip:.1f}s/클립)", flush=True)
        if a.limit_clips and n_clip >= a.limit_clips:
            break
    man.close(); log.close()
    missing = [v for v in clips if v not in done]
    print(f"완료 {len(done)}/{len(clips)} 클립. 원천 zip에서 못 찾은 영상 {len(missing)}개" + (f" (예: {missing[:3]})" if missing else ""))
    yaml = out / "data_day.yaml"
    yaml.write_text(f"path: {out.as_posix()}\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n  0: person\n",
                    encoding="utf-8")
    print(f"YOLO 설정: {yaml}")


if __name__ == "__main__":
    args = parse_args()
    if args.step == "plan":
        plan(args)
    else:
        extract(args)
