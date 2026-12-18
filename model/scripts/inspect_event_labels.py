"""
사건사고데이터이미지 라벨 확인용 그림 (B안 조사: attributes.value·track_id가 쓰러진 사람을 가리키는지)

이벤트마다 영상 몇 개를 골라 전조 끝 / 쓰러짐 시작 1초 뒤 / 쓰러짐 중간 / 쓰러짐 끝 프레임에
박스를 그린다. 사람 박스는 value=1 빨강, value=0 파랑, 그 밖(탈것·탑승자)은 회색.
박스 위에 "이름 t<track_id> v<value> r<가로/세로>"를 적는다.
그림은 저장소 밖 --out 에만 쓰고 커밋하지 않는다(AI Hub 재배포 금지).

사용 예 (Git Bash, model/ 폴더에서)
  py -3.11 scripts/inspect_event_labels.py --src "C:/Object Detection/Data/Night" --out C:/night_ir_event_inspect --videos 3
"""
import argparse
import json
import os
import random
import sys
import zipfile
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from convert_night_ir_event import LABEL_ZIPS, SRC_ZIPS, parse_scene, stem_of  # noqa: E402
from convert_night_ir_person import _zip_name  # noqa: E402

FALL_EVENTS = ["쓰러짐", "충돌(사람vs사람)", "자전거낙차", "킥보드낙차", "킥보드낙차(자전거낙차)",
               "자전거주행(행인넘어짐)", "킥보드주행(행인넘어짐)"]


def main():
    import cv2
    import numpy as np
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--videos", type=int, default=3, help="이벤트마다 그릴 영상 수")
    ap.add_argument("--label-zip", default="2.Validation/라벨링데이터/VL_사건사고데이터이미지.zip")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    vids = defaultdict(list)  # (event, scene, video) → [(image_id, sub_event, stem, anns)]
    with zipfile.ZipFile(os.path.join(a.src, a.label_zip)) as z:
        for info in z.infolist():
            if not info.filename.endswith(".json"):
                continue
            d = json.loads(z.read(info).decode("utf-8-sig"))
            im = d["image"]
            if im.get("camera_type") != "IR" or im.get("event_name") not in FALL_EVENTS:
                continue
            parts = _zip_name(info).split("/")
            if parse_scene(parts[-3])[0] is None or not parse_scene(parts[-3])[0].startswith("R"):
                continue
            vids[(im["event_name"], parts[-3], parts[-2])].append(
                (int(im["image_id"]), im.get("sub_event_name"), stem_of(parts[-1]), d.get("annotation") or []))

    rng = random.Random(a.seed)
    picks = []
    for ev in FALL_EVENTS:
        keys = sorted(k for k in vids if k[0] == ev)
        for k in rng.sample(keys, min(a.videos, len(keys))):
            fr = sorted(vids[k])
            fall = [f for f in fr if f[1] == "쓰러짐"]
            pre = [f for f in fr if f[1] == "전조"]
            if not fall:
                continue
            sel = ([("pre_end", pre[-1])] if pre else []) + [
                ("fall_1s", fall[min(15, len(fall) - 1)]), ("fall_mid", fall[len(fall) // 2]), ("fall_end", fall[-1])]
            picks += [(ev, k, tag, f) for tag, f in sel]

    need = {f[2] for *_, f in picks}
    idx = {}
    for rel in SRC_ZIPS:
        with zipfile.ZipFile(os.path.join(a.src, rel)) as z:
            for info in z.infolist():
                s = stem_of(_zip_name(info))
                if s in need:
                    idx[s] = (os.path.join(a.src, rel), info.filename)
    os.makedirs(a.out, exist_ok=True)
    for ev, (_, scene, vid), tag, (iid, sub, stem, anns) in picks:
        if stem not in idx:
            continue
        zp, member = idx[stem]
        with zipfile.ZipFile(zp) as z:
            img = cv2.imdecode(np.frombuffer(z.read(member), np.uint8), cv2.IMREAD_COLOR)
        for an in anns:
            b, name = an["bndbox"], an["property"]["name"]
            at = an.get("attributes") or {}
            x1, y1, x2, y2 = int(b["xmin"]), int(b["ymin"]), int(b["xmax"]), int(b["ymax"])
            col = (128, 128, 128) if name != "사람" else ((0, 0, 255) if at.get("value") == 1 else (255, 128, 0))
            cv2.rectangle(img, (x1, y1), (x2, y2), col, 2)
            r = (x2 - x1) / max(y2 - y1, 1)
            label = f"{'P' if name == '사람' else 'X'} t{at.get('track_id')} v{at.get('value')} r{r:.2f}"
            cv2.putText(img, label, (x1, max(12, y1 - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 1)
        cv2.putText(img, f"{ev} {scene}/{vid} #{iid} {sub} ({tag})", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        ok, buf = cv2.imencode(".jpg", img)
        if ok:
            buf.tofile(os.path.join(a.out, f"{FALL_EVENTS.index(ev)}_{scene}_{vid}_{tag}.jpg"))
    print(f"{len(picks)}장 → {a.out}")


if __name__ == "__main__":
    main()
