"""
교육장 카메라 녹화본에서 오탐 후보와 사람 프레임을 뽑아 라벨링용 데이터로 저장한다.

녹화 파일은 <raw>/<camera>/2026-12-28_00-32-58-114457.mp4 처럼 이름이 녹화 시작 시각(UTC, 뒤 6자리는
마이크로초)이다. 영상을 순서대로 읽어 --every 초마다 한 장씩 추론하고(engine/app/detection_adapter.py의
DetectionAdapter와 같은 imgsz·중복 박스 제거), 프레임마다 아래 저장 사유를 정한다. 해당하는 사유는 모두 기록한다.
탐지 conf는 --conf(기본 0.10)이며 엔진의 DETECTION_CONF 환경변수는 읽지 않는다(엔진 임계값을 올려도 낮은 conf 후보를 계속 모으기 위함).
사람인지 오탐인지는 검수에서 정하므로 conf 0.30 이상도 normal_conf로 뽑는다.

박스별 사유(box_reason): 박스마다 아래 중 하나
  fixed        같은 카메라에서 IoU 0.7 이상으로 같은 자리에 있는 박스가 2분 넘게 끊기지 않고 30분 이상 계속 나옴.
               같은 자리를 마지막으로 본 뒤 2분을 넘겨 다시 나오면 처음 본 시각부터 다시 센다.
               30분 넘게 앉아 있는 사람도 fixed가 될 수 있다(사람인지 오탐인지는 검수에서 정한다)
  low_conf     fixed가 아니고 conf가 0.10 이상 0.30 미만
  normal_conf  fixed가 아니고 conf가 0.30 이상
  (fixed 박스는 conf를 보지 않는다. conf가 0.10 미만인 박스는 --conf를 낮췄을 때만 생기며 box_reason이 비어 있다)
  (--every가 2분보다 크면 같은 자리가 항상 끊긴 것으로 계산돼 fixed를 알 수 없으므로 오류로 끝낸다)
프레임별 사유(reasons): 위 세 가지 중 프레임 안에 해당 박스가 있는 것 + 빈 시간대 사유
  empty_box    --notes 에서 type이 empty(사람 없음)인 시간에 박스가 있음
  background   empty 시간인데 박스가 없음
  그래서 conf 0.10 이상인 박스가 있는 프레임은 fixed·low_conf·normal_conf 중 하나 이상에 반드시 들어간다.
  고정 박스가 모든 프레임에 있어도 다른 위치의 low_conf·normal_conf 박스는 따로 뽑힌다.

후보 줄이기와 고르기는 사유마다 따로 한다.
  1) 같은 카메라·같은 사유에서 직전에 남긴 장면과 박스 수가 같고 모든 박스가 IoU 0.8 이상이면 5분 안에는
     그 사유의 후보로 다시 남기지 않는다(background는 5분에 한 장). 비교는 프레임의 모든 박스로 한다.
  2) 카메라·KST 날짜·사유별로, 그 사유의 후보 전체에서 시간대(KST 시)별로 고르게 --max-per-reason 장까지
     고른다. 여러 사유로 뽑힌 프레임은 한 번만 저장한다(저장 장수는 사유별 장수의 합보다 적을 수 있음).
  3) 고른 프레임만 영상을 다시 읽어 저장한다(이미지를 메모리에 쌓지 않는다).

--notes CSV: 열은 camera,date,start,end,type,memo. 시각은 KST, date는 YYYY-MM-DD, start·end는 HH:MM 또는
HH:MM:SS(end는 포함하지 않음, start보다 늦어야 하며 자정을 넘는 구간은 두 줄로 나눠 쓴다).
type은 empty(사람 없음), person, object 중 하나이고 판정에는 empty만 쓴다.

출력 (<out>/, 비어 있지 않으면 덮어쓰지 않고 오류로 끝낸다)
  images/<camera>_<KST 날짜>_<HHMMSS>.jpg   원본 해상도, 박스 없음
  labels/<같은 이름>.txt                     YOLO 초안(class 0, 정규화 xywh, conf 없음, 박스 없으면 빈 파일)
  preview/<같은 이름>.jpg                    박스 번호·conf를 그린 확인용 이미지
  boxes.csv                                  박스마다 한 줄(box_index는 라벨 파일의 줄 순서, 0부터).
                                             reasons는 프레임의 사유(빈 시간대 여부 포함), box_reason은 박스의
                                             사유(fixed·low_conf·normal_conf). verdict·fp_type은 사람이 채우는
                                             빈 열. 박스 없는 이미지는 줄이 없음
  summary.txt                                카메라·날짜·사유별 장수(한 이미지가 여러 사유에 셀 수 있음)와
                                             중복 없는 저장 이미지 수, conf 구간별 박스 수, 읽지 못한 파일

사용 예 (model/ 폴더에서)
  python scripts/extract_fp_candidates.py --raw D:/raw --model D:/weights/v4.pt --out D:/fp_cam34 \\
    --notes D:/notes.csv --cams cam3 cam4 --date 2026-12-28
  python scripts/extract_fp_candidates.py ... --limit-minutes 10   # 파일마다 앞 10분만 (시험용)
"""
import argparse
import csv
import importlib.util
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import numpy as np

KST = timezone(timedelta(hours=9))  # 한국은 서머타임이 없어 고정 +9시간으로 둔다(tzdata 불필요)
UTC = timezone.utc
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 프레임의 저장 사유. 기록할 때 이 순서로 적는다. 박스마다 정하는 사유는 BOX_REASONS 세 가지.
REASONS = ("empty_box", "fixed", "low_conf", "normal_conf", "background")
BOX_REASONS = ("fixed", "low_conf", "normal_conf")
NOTE_TYPES = ("empty", "person", "object")

# 아래 기준값은 작업 요청 사양이다. 같은 위치(IoU)·시간 간격·conf 구간은 실제 녹화본을 보고 조정한다.
FIXED_IOU = 0.7                      # 같은 위치로 보는 박스 겹침
FIXED_GAP_MS = 30 * 60 * 1000        # 같은 자리를 처음 본 뒤 이만큼 이상 지나면 fixed
FIXED_MAX_GAP_MS = 2 * 60 * 1000     # 같은 자리를 마지막으로 본 뒤 이 안에 다시 나오면 계속 있는 것으로 봄(넘으면 처음부터 다시 셈)
LOW_CONF_MIN = 0.10                  # 이 이상 NORMAL_CONF 미만이면 low_conf (엔진 운영 conf와 같은 하한)
NORMAL_CONF = 0.30                   # 이 이상이면 normal_conf. 사람인지 오탐인지는 검수에서 정하므로 낮게 둠
SAME_SCENE_IOU = 0.8                 # 직전 저장 장면과 같은 장면으로 보는 박스 겹침
SAME_SCENE_MS = 5 * 60 * 1000        # 같은 장면은 이 시간 안에 다시 남기지 않음
CONF_BIN_EDGES = (0.10, 0.20, 0.30, 0.50, 0.70, 0.90)   # summary의 conf 구간 경계 (사유 기준값 포함)

BOX_COLUMNS = ["image", "camera", "time_kst", "reasons", "box_index", "box_reason", "conf",
               "x1", "y1", "x2", "y2", "box_height", "verdict", "fp_type"]

_NAME_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})_(\d{2})-(\d{2})-(\d{2})-(\d{6})\.mp4$", re.IGNORECASE)


# ---------- 시각 ----------

def parse_start_ms(filename):
    """파일 이름(녹화 시작 시각, UTC)을 UTC epoch ms로 바꾼다. 형식이 다르면 None."""
    m = _NAME_RE.match(os.path.basename(filename))
    if not m:
        return None
    y, mo, d, h, mi, s, us = (int(g) for g in m.groups())
    try:
        dt = datetime(y, mo, d, h, mi, s, tzinfo=UTC)
    except ValueError:
        return None
    return int(dt.timestamp()) * 1000 + us // 1000


def kst_datetime(ts_ms):
    """UTC epoch ms를 KST datetime(밀리초까지)으로 바꾼다."""
    return datetime.fromtimestamp(ts_ms // 1000, KST).replace(microsecond=ts_ms % 1000 * 1000)


def kst_date_str(ts_ms):
    """KST 날짜 문자열(YYYY-MM-DD)."""
    return kst_datetime(ts_ms).strftime("%Y-%m-%d")


def kst_clock_str(ts_ms):
    """KST 시각 문자열(HHMMSS). 파일 이름에 쓴다."""
    return kst_datetime(ts_ms).strftime("%H%M%S")


def kst_label(ts_ms):
    """boxes.csv의 time_kst 문자열(YYYY-MM-DD HH:MM:SS.mmm)."""
    dt = kst_datetime(ts_ms)
    return dt.strftime("%Y-%m-%d %H:%M:%S") + f".{dt.microsecond // 1000:03d}"


def kst_day_range_ms(date_str):
    """KST 날짜의 [시작, 다음 날 시작) 구간을 UTC epoch ms로 돌려준다."""
    day = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=KST)
    start = int(day.timestamp()) * 1000
    return start, start + 24 * 3600 * 1000


# ---------- 시간 메모 ----------

@dataclass(frozen=True)
class Note:
    """시간 메모 한 줄. 시각은 UTC epoch ms, 구간은 [start_ms, end_ms)."""

    camera: str
    start_ms: int
    end_ms: int
    type: str
    memo: str = ""


def _parse_clock(text, where):
    """'HH:MM' 또는 'HH:MM:SS'를 (시, 분, 초)로 바꾼다."""
    parts = text.strip().split(":")
    try:
        nums = [int(p) for p in parts]
    except ValueError:
        nums = []
    if len(nums) not in (2, 3):
        raise ValueError(f"{where}: 시각 형식이 HH:MM 또는 HH:MM:SS가 아님: {text!r}")
    return nums if len(nums) == 3 else nums + [0]


def _kst_ms(date_str, clock, where):
    """KST 날짜·시각을 UTC epoch ms로 바꾼다."""
    try:
        base = datetime.strptime(date_str.strip(), "%Y-%m-%d")
        dt = base.replace(hour=clock[0], minute=clock[1], second=clock[2], tzinfo=KST)
    except ValueError as e:
        raise ValueError(f"{where}: 날짜·시각이 올바르지 않음: {e}") from e
    return int(dt.timestamp()) * 1000


def load_notes(path):
    """시간 메모 CSV를 읽는다. 형식이 틀리면 줄 번호를 넣어 ValueError를 낸다."""
    notes = []
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = {"camera", "date", "start", "end", "type"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: 필요한 열이 없음: {', '.join(sorted(missing))}")
        for row in reader:
            where = f"{os.path.basename(path)} {reader.line_num}번째 줄"
            kind = (row["type"] or "").strip()
            if kind not in NOTE_TYPES:
                raise ValueError(f"{where}: type은 {'/'.join(NOTE_TYPES)} 중 하나여야 함: {kind!r}")
            start = _kst_ms(row["date"], _parse_clock(row["start"], where), where)
            end = _kst_ms(row["date"], _parse_clock(row["end"], where), where)
            if end <= start:
                raise ValueError(f"{where}: end가 start보다 늦어야 함 (자정을 넘으면 두 줄로 나눠 쓰기)")
            notes.append(Note((row["camera"] or "").strip(), start, end, kind, (row.get("memo") or "").strip()))
    return notes


def note_types_at(notes, camera, ts_ms):
    """그 카메라에서 ts_ms를 덮는 메모의 type 집합."""
    return {n.type for n in notes if n.camera == camera and n.start_ms <= ts_ms < n.end_ms}


# ---------- 박스 ----------

def iou(a, b):
    """두 박스 [x1, y1, x2, y2(, conf)]의 IoU. 겹치지 않으면 0."""
    ix = min(a[2], b[2]) - max(a[0], b[0])
    iy = min(a[3], b[3]) - max(a[1], b[1])
    if ix <= 0 or iy <= 0:
        return 0.0
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def _iou_many(boxes, b):
    """N개 박스(N, 4)와 박스 하나의 IoU를 한 번에 구한다."""
    ix = np.minimum(boxes[:, 2], b[2]) - np.maximum(boxes[:, 0], b[0])
    iy = np.minimum(boxes[:, 3], b[3]) - np.maximum(boxes[:, 1], b[1])
    inter = np.clip(ix, 0, None) * np.clip(iy, 0, None)
    union = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return np.divide(inter, union, out=np.zeros_like(inter), where=union > 0)


def same_scene(prev_boxes, boxes, thr=SAME_SCENE_IOU):
    """박스 수가 같고 모든 박스가 하나씩 짝지어 IoU thr 이상이면 같은 장면."""
    if len(prev_boxes) != len(boxes):
        return False
    pairs = sorted(((iou(a, b), i, j) for i, a in enumerate(prev_boxes) for j, b in enumerate(boxes)),
                   reverse=True)
    used_i, used_j, matched = set(), set(), 0
    for value, i, j in pairs:
        if value < thr:
            break
        if i in used_i or j in used_j:
            continue
        used_i.add(i)
        used_j.add(j)
        matched += 1
    return matched == len(boxes)


class FixedMemory:
    """카메라 하나에서 본 박스 자리를 기억해, 같은 자리에 박스가 끊기지 않고 30분 이상 나오는지 확인한다."""

    def __init__(self, iou_thr=FIXED_IOU, gap_ms=FIXED_GAP_MS, max_gap_ms=FIXED_MAX_GAP_MS):
        """iou_thr 이상 겹치면 같은 자리. 처음 본 뒤 gap_ms 이상 지나면 fixed, 마지막으로 본 뒤 max_gap_ms를 넘기면 끊긴 것."""
        self.iou_thr = iou_thr
        self.gap_ms = gap_ms
        self.max_gap_ms = max_gap_ms
        self._boxes = np.zeros((256, 4))
        self._first = np.zeros(256, dtype=np.int64)  # 이어서 보이기 시작한 시각
        self._last = np.zeros(256, dtype=np.int64)   # 마지막으로 본 시각
        self._n = 0

    def check(self, box, ts_ms):
        """같은 자리에서 gap_ms 이상 끊김 없이 보였으면 True. 새 자리면 기억에 넣는다."""
        b = np.asarray(box[:4], dtype=float)
        if self._n:
            same = np.flatnonzero(_iou_many(self._boxes[:self._n], b) >= self.iou_thr)
            if len(same):
                # 마지막으로 본 뒤 max_gap_ms 이내면 이어서 보인 것이라 마지막 시각만 갱신하고,
                # 그보다 오래 끊겼으면 처음 본 시각도 지금으로 다시 잡는다(자리 기준 상자는 그대로라 밀려도 이어붙지 않음)
                broken = same[ts_ms - self._last[same] > self.max_gap_ms]
                self._first[broken] = ts_ms
                self._last[same] = ts_ms
                return bool((ts_ms - self._first[same] >= self.gap_ms).any())
        if self._n == len(self._boxes):
            self._boxes = np.vstack([self._boxes, np.zeros_like(self._boxes)])
            self._first = np.concatenate([self._first, np.zeros_like(self._first)])
            self._last = np.concatenate([self._last, np.zeros_like(self._last)])
        self._boxes[self._n] = b
        self._first[self._n] = ts_ms
        self._last[self._n] = ts_ms
        self._n += 1
        return False


def classify_boxes(boxes, fixed_flags):
    """박스마다 box_reason을 정한다. fixed는 conf를 보지 않고, 나머지는 conf로 low_conf·normal_conf. 0.10 미만은 ''."""
    reasons = []
    for box, fixed in zip(boxes, fixed_flags):
        if fixed:
            reasons.append("fixed")
        elif box[4] >= NORMAL_CONF:
            reasons.append("normal_conf")
        elif box[4] >= LOW_CONF_MIN:
            reasons.append("low_conf")
        else:
            reasons.append("")
    return reasons


def decide_reasons(boxes, empty_time, box_reasons):
    """프레임의 저장 사유를 모두 정한다(REASONS 순서). 해당하는 사유가 없으면 빈 목록."""
    reasons = []
    if empty_time and boxes:
        reasons.append("empty_box")
    reasons += [r for r in BOX_REASONS if r in box_reasons]
    if empty_time and not boxes:
        reasons.append("background")
    return reasons


class SceneDeduper:
    """같은 카메라·같은 사유에서 직전에 남긴 장면과 같은 장면이 5분 안에 또 나오면 버린다."""

    def __init__(self, window_ms=SAME_SCENE_MS, iou_thr=SAME_SCENE_IOU):
        """window_ms 안에서 iou_thr 이상이면 같은 장면으로 본다."""
        self.window_ms = window_ms
        self.iou_thr = iou_thr
        self._last = {}  # (camera, reason) -> (ts_ms, 박스 목록)

    def keep(self, camera, reason, ts_ms, boxes):
        """후보로 남겨야 하면 True(직전 장면을 이 장면으로 바꿈), 중복이면 False."""
        key = (camera, reason)
        prev = self._last.get(key)
        if prev is not None and 0 <= ts_ms - prev[0] < self.window_ms:
            # background는 박스가 없어 장면 비교 없이 5분에 한 장만 남김
            if reason == "background" or same_scene(prev[1], boxes, self.iou_thr):
                return False
        self._last[key] = (ts_ms, [tuple(b[:4]) for b in boxes])
        return True


# ---------- 후보 선택 ----------

@dataclass
class Candidate:
    """저장 후보 한 장(이미지는 갖지 않고 어느 파일의 몇 번째 샘플인지만 기억)."""

    camera: str
    ts_ms: int
    path: str
    idx: int
    width: int
    height: int
    boxes: list
    reasons: list = field(default_factory=list)      # 이 프레임에 해당하는 사유 전부 (boxes.csv에 기록)
    box_reasons: list = field(default_factory=list)  # 박스마다 fixed · low_conf · normal_conf (boxes와 같은 순서)
    pool: list = field(default_factory=list)         # 5분 중복 제거를 통과해 고르기 후보가 되는 사유

    @property
    def date(self):
        """KST 날짜(YYYY-MM-DD)."""
        return kst_date_str(self.ts_ms)

    @property
    def hour(self):
        """KST 시(0~23). 시간대별로 고르게 고를 때 쓴다."""
        return kst_datetime(self.ts_ms).hour


def evenly_spaced(items, k):
    """items(시간순)에서 간격이 고른 k개를 고른다."""
    n = len(items)
    if k >= n:
        return list(items)
    return [items[int((i + 0.5) * n / k)] for i in range(k)]


def pick_spread(cands, limit):
    """후보를 KST 시 단위 묶음에 고르게 나눠 limit장까지 고른다(시간순으로 돌려줌)."""
    cands = sorted(cands, key=lambda c: c.ts_ms)
    if len(cands) <= limit:
        return cands
    buckets = defaultdict(list)
    for c in cands:
        buckets[(kst_date_str(c.ts_ms), c.hour)].append(c)
    quota = {key: 0 for key in buckets}
    remaining = limit
    active = sorted(buckets)
    # 묶음마다 같은 몫을 나눠 주고, 후보가 모자란 묶음의 남는 몫은 다음 바퀴에 나머지 묶음에 다시 나눔
    while remaining > 0 and active:
        share = max(remaining // len(active), 1)
        still = []
        for key in active:
            take = min(share, len(buckets[key]) - quota[key], remaining)
            quota[key] += take
            remaining -= take
            if quota[key] < len(buckets[key]):
                still.append(key)
            if remaining == 0:
                break
        active = still
    picked = []
    for key in sorted(buckets):
        picked += evenly_spaced(buckets[key], quota[key])
    return sorted(picked, key=lambda c: c.ts_ms)


def select_candidates(cands, limit):
    """사유마다 (카메라, KST 날짜, 사유)별로 그 사유의 후보 전체에서 limit장까지 골라 합친다.

    (합친 후보를 (카메라, 시각) 순으로, 묶음별로 고른 후보 {(카메라, 날짜, 사유): [후보]})를 돌려준다.
    여러 사유로 뽑힌 후보는 합친 목록에 한 번만 들어간다.
    """
    groups = defaultdict(list)
    for c in cands:
        for reason in c.pool:
            groups[(c.camera, c.date, reason)].append(c)
    picked = {key: pick_spread(groups[key], limit) for key in sorted(groups)}
    chosen, seen = [], set()
    for items in picked.values():
        for c in items:
            if id(c) not in seen:
                seen.add(id(c))
                chosen.append(c)
    return sorted(chosen, key=lambda c: (c.camera, c.ts_ms)), picked


def assign_names(cands):
    """저장 파일 이름(확장자 제외)을 정한다: <camera>_<KST 날짜>_<HHMMSS>. 같은 초가 겹치면 _<ms>를 붙인다."""
    names, used = {}, set()
    for c in cands:
        base = f"{c.camera}_{c.date}_{kst_clock_str(c.ts_ms)}"
        name = base
        if name in used:
            name = f"{base}_{c.ts_ms % 1000:03d}"
        n = 2
        while name in used:
            name = f"{base}_{c.ts_ms % 1000:03d}_{n}"
            n += 1
        used.add(name)
        names[id(c)] = name
    return names


# ---------- 영상 읽기 ----------

@dataclass
class VideoStats:
    """영상 한 개를 읽은 결과. error가 있거나 frames가 0이면 읽지 못한 파일로 기록한다."""

    frames: int = 0
    error: str = None


def iter_sampled(path, every_ms, limit_ms=None, want=None, stats=None):
    """영상을 끝까지 읽으며 every_ms마다 한 장씩 (샘플 번호, 영상 안 시각 ms, 프레임)을 낸다.

    프레임 수는 믿지 않고 읽기가 실패할 때까지 읽는다(녹화 중에 복사된 파일 대비).
    want(샘플 번호 집합)를 주면 그 프레임만 내고 마지막 번호를 낸 뒤 멈춘다.
    """
    import cv2
    stats = stats if stats is not None else VideoStats()
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        stats.error = "열 수 없음"
        return
    fps = cap.get(cv2.CAP_PROP_FPS) or 0
    last_idx, n = -1, 0
    last_wanted = max(want) if want else None
    try:
        while True:
            try:
                ok = cap.grab()
            except cv2.error as e:
                stats.error = f"읽기 오류: {e}"
                break
            if not ok:
                break
            pos = cap.get(cv2.CAP_PROP_POS_MSEC)
            if pos <= 0 and n > 0 and fps > 0:
                pos = n * 1000.0 / fps  # 시각 정보가 없는 파일은 프레임 번호로 계산
            n += 1
            if limit_ms is not None and pos > limit_ms:
                break
            idx = int(pos // every_ms)
            if idx <= last_idx:
                continue
            last_idx = idx
            if want is not None and idx not in want:
                continue
            ok, frame = cap.retrieve()
            if not ok:
                continue
            yield idx, int(round(pos)), frame
            if last_wanted is not None and idx >= last_wanted:
                break
    finally:
        stats.frames = n
        cap.release()


def find_videos(raw, camera, date_str=None):
    """<raw>/<camera>의 녹화 파일을 시작 시각 순으로 [(경로, 시작 ms)]로 돌려준다. (목록, 이름이 다른 파일들)."""
    folder = os.path.join(raw, camera)
    items, bad = [], []
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith(".mp4"):
            continue
        start = parse_start_ms(name)
        if start is None:
            bad.append(os.path.join(folder, name))
        else:
            items.append((start, os.path.join(folder, name)))
    items.sort()
    if date_str:
        # 파일 길이를 모르므로 다음 파일 시작 전까지를 그 파일의 범위로 보고 그날과 겹치는 파일만 남긴다
        day_start, day_end = kst_day_range_ms(date_str)
        kept = []
        for i, (start, path) in enumerate(items):
            next_start = items[i + 1][0] if i + 1 < len(items) else None
            if start < day_end and (next_start is None or next_start > day_start):
                kept.append((start, path))
        items = kept
    return [(path, start) for start, path in items], bad


# ---------- 탐지 ----------

def _load_nested_keep_indices():
    """engine/app/box_filter.py의 중복 박스 제거 함수를 파일 경로로 불러온다(엔진 코드를 그대로 씀)."""
    # 주의: 엔진의 engine/app/box_filter.py 파일 이름이나 nested_keep_indices 함수가 바뀌면 이 스크립트도 함께 고쳐야 한다.
    # 엔진과 같은 중복 박스 제거를 쓰려고 import하지 않고 파일 경로로 직접 불러온다(model 폴더는 engine을 패키지로 보지 않음).
    path = os.path.join(ROOT, "engine", "app", "box_filter.py")
    spec = importlib.util.spec_from_file_location("engine_box_filter", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.nested_keep_indices


def make_detector(model_path, imgsz, conf):
    """YOLO 가중치를 불러와 프레임 → [(x1, y1, x2, y2, conf)] 함수를 만든다(imgsz·중복 박스 제거는 DetectionAdapter와 같음)."""
    try:
        from ultralytics import YOLO  # torch·ultralytics는 추론할 때만 불러온다
    except ImportError:
        sys.exit("오류: ultralytics를 불러올 수 없음 (model/requirements.txt 설치, torch는 CUDA 버전에 맞춰 따로 설치)")
    nested_keep_indices = _load_nested_keep_indices()
    model = YOLO(model_path)

    def detect(frame):
        results = model.predict(source=frame, imgsz=imgsz, conf=conf, verbose=False)
        boxes = results[0].boxes
        # 같은 사람 위에 겹쳐 잡힌 좁은 박스는 엔진과 똑같이 추적 전에 버린다
        if len(boxes) > 1:
            keep = nested_keep_indices(boxes.xyxy.tolist(), boxes.conf.tolist())
            if len(keep) < len(boxes):
                boxes = boxes[keep]
        return [(x1, y1, x2, y2, c) for (x1, y1, x2, y2), c in zip(boxes.xyxy.tolist(), boxes.conf.tolist())]

    return detect


# ---------- 1단계: 후보 모으기 ----------

@dataclass
class Collected:
    """1단계 결과."""

    candidates: list = field(default_factory=list)
    inferred: Counter = field(default_factory=Counter)      # (카메라, 날짜) -> 추론한 프레임 수
    conf_all: Counter = field(default_factory=Counter)      # conf 구간 -> 추론한 모든 박스 수
    unreadable: list = field(default_factory=list)          # (경로, 사유)


def conf_bin(conf):
    """conf가 속한 구간 이름."""
    edges = CONF_BIN_EDGES
    if conf < edges[0]:
        return f"{edges[0]:.2f} 미만"
    for lo, hi in zip(edges, edges[1:]):
        if conf < hi:
            return f"{lo:.2f}~{hi:.2f}"
    return f"{edges[-1]:.2f} 이상"


def conf_bin_order():
    """conf 구간 이름을 작은 값부터 순서대로."""
    edges = CONF_BIN_EDGES
    return ([f"{edges[0]:.2f} 미만"] + [f"{lo:.2f}~{hi:.2f}" for lo, hi in zip(edges, edges[1:])]
            + [f"{edges[-1]:.2f} 이상"])


def collect_candidates(videos, detect, notes, every_ms, date_str=None, limit_ms=None, log=print):
    """카메라별 영상을 시간순으로 읽으며 후보(이미지 없음)를 모은다. videos: {카메라: [(경로, 시작 ms)]}."""
    out = Collected()
    for camera, items in videos.items():
        fixed = FixedMemory()
        dedup = SceneDeduper()
        for path, start_ms in items:
            stats = VideoStats()
            before = len(out.candidates)
            sampled = 0
            for idx, pos_ms, frame in iter_sampled(path, every_ms, limit_ms, stats=stats):
                ts = start_ms + pos_ms
                if date_str and kst_date_str(ts) != date_str:
                    continue
                height, width = frame.shape[:2]
                boxes = [tuple(float(v) for v in b) for b in detect(frame)]
                sampled += 1
                out.inferred[(camera, kst_date_str(ts))] += 1
                for b in boxes:
                    out.conf_all[conf_bin(b[4])] += 1
                # 위치 기억은 후보가 아닌 프레임도 모두 갱신해야 같은 자리가 이어서 보인 시간을 셀 수 있다
                fixed_flags = [fixed.check(b, ts) for b in boxes]
                box_reasons = classify_boxes(boxes, fixed_flags)
                empty_time = "empty" in note_types_at(notes, camera, ts)
                reasons = decide_reasons(boxes, empty_time, box_reasons)
                # 5분 중복 제거는 사유마다 따로(모든 사유에 대해 판단해야 사유별 직전 장면이 갱신됨)
                pool = [r for r in reasons if dedup.keep(camera, r, ts, boxes)]
                if pool:
                    out.candidates.append(
                        Candidate(camera, ts, path, idx, width, height, boxes, reasons, box_reasons, pool))
            if stats.error or stats.frames == 0:
                out.unreadable.append((path, stats.error or "프레임을 읽지 못함"))
            log(f"[{camera}] {os.path.basename(path)}: 읽은 프레임 {stats.frames}, 추론 {sampled}, "
                f"후보 {len(out.candidates) - before}")
    return out


# ---------- 2단계: 고른 프레임 저장 ----------

def yolo_label_lines(boxes, width, height):
    """픽셀 박스를 YOLO 초안 줄(class 0, 정규화 xywh, conf 없음) 목록으로 바꾼다."""
    lines = []
    for x1, y1, x2, y2, _conf in boxes:
        x1, x2 = min(max(x1, 0), width), min(max(x2, 0), width)
        y1, y2 = min(max(y1, 0), height), min(max(y2, 0), height)
        if x2 <= x1 or y2 <= y1:
            continue
        lines.append(f"0 {(x1 + x2) / 2 / width:.6f} {(y1 + y2) / 2 / height:.6f} "
                     f"{(x2 - x1) / width:.6f} {(y2 - y1) / height:.6f}")
    return lines


def _imwrite(path, image, quality=95):
    """한글 경로에서도 저장되도록 인코딩한 뒤 파일로 쓴다."""
    import cv2
    ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise OSError(f"JPEG 인코딩 실패: {path}")
    buf.tofile(path)


def draw_preview(frame, boxes):
    """박스 번호와 conf를 그린 확인용 사본을 만든다(원본은 그대로)."""
    import cv2
    img = frame.copy()
    h, w = img.shape[:2]
    thickness = max(2, round(min(h, w) / 360))
    scale = max(0.5, min(h, w) / 720 * 0.6)
    for i, (x1, y1, x2, y2, conf) in enumerate(boxes):
        p1, p2 = (int(round(x1)), int(round(y1))), (int(round(x2)), int(round(y2)))
        cv2.rectangle(img, p1, p2, (0, 255, 0), thickness)
        cv2.putText(img, f"#{i} {conf:.2f}", (p1[0], max(int(18 * scale), p1[1] - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 255, 0), max(1, thickness - 1))
    return img


def save_selected(chosen, names, out_dir, every_ms, limit_ms=None, log=print):
    """고른 후보의 프레임만 다시 읽어 images · labels · preview로 저장한다. (저장한 후보, 저장 못 한 후보)."""
    for sub in ("images", "labels", "preview"):
        os.makedirs(os.path.join(out_dir, sub), exist_ok=True)
    by_file = defaultdict(dict)
    for c in chosen:
        by_file[c.path][c.idx] = c
    saved, failed = [], []
    for path in sorted(by_file):
        wanted = by_file[path]
        got = set()
        for idx, _pos, frame in iter_sampled(path, every_ms, limit_ms, want=set(wanted)):
            c = wanted[idx]
            name = names[id(c)]
            _imwrite(os.path.join(out_dir, "images", name + ".jpg"), frame)
            with open(os.path.join(out_dir, "labels", name + ".txt"), "w", encoding="utf-8", newline="\n") as f:
                f.write("".join(line + "\n" for line in yolo_label_lines(c.boxes, c.width, c.height)))
            _imwrite(os.path.join(out_dir, "preview", name + ".jpg"), draw_preview(frame, c.boxes))
            got.add(idx)
            saved.append(c)
        failed += [wanted[i] for i in sorted(set(wanted) - got)]
        log(f"[저장] {os.path.basename(path)}: {len(got)}/{len(wanted)}장")
    return sorted(saved, key=lambda c: (c.camera, c.ts_ms)), failed


def write_boxes_csv(path, saved, names):
    """박스마다 한 줄씩 boxes.csv를 쓴다(verdict·fp_type은 사람이 채우는 빈 열)."""
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(BOX_COLUMNS)
        for c in saved:
            for i, (x1, y1, x2, y2, conf) in enumerate(c.boxes):
                w.writerow([names[id(c)] + ".jpg", c.camera, kst_label(c.ts_ms), ";".join(c.reasons), i,
                            c.box_reasons[i], f"{conf:.3f}", f"{x1:.1f}", f"{y1:.1f}", f"{x2:.1f}",
                            f"{y2:.1f}", f"{y2 - y1:.1f}", "", ""])


def build_summary(args_text, collected, picked, saved, failed, missing_dirs, bad_names):
    """summary.txt 내용을 만든다. picked는 select_candidates가 돌려준 묶음별 선택 결과."""
    lines = ["[설정]"] + [f"  {t}" for t in args_text]
    saved_ids = {id(c) for c in saved}
    pool_count = Counter((c.camera, c.date, r) for c in collected.candidates for r in c.pool)
    picked_count = {key: sum(1 for c in items if id(c) in saved_ids) for key, items in picked.items()}
    lines += ["", "[카메라·날짜·사유별 장수] 선택 / 후보(5분 중복 제거 후)",
              "  한 이미지가 여러 사유에 셀 수 있어 사유별 장수의 합은 중복 없는 이미지 수보다 클 수 있음"]
    for key in sorted(pool_count, key=lambda k: (k[0], k[1], REASONS.index(k[2]))):
        lines.append(f"  {key[0]} {key[1]} {key[2]}: {picked_count.get(key, 0)}장 / {pool_count[key]}장")
    if not pool_count:
        lines.append("  (후보 없음)")
    unique = Counter((c.camera, c.date) for c in saved)
    lines += ["", "[중복 없는 저장 이미지]"]
    lines += [f"  {key[0]} {key[1]}: {unique[key]}장" for key in sorted(unique)]
    lines.append(f"  전체: {len(saved)}장 (사유별 선택 장수의 합 {sum(picked_count.values())}장)")
    lines += ["", "[추론한 프레임 수]"]
    for key in sorted(collected.inferred):
        lines.append(f"  {key[0]} {key[1]}: {collected.inferred[key]}장")
    saved_conf = Counter(conf_bin(b[4]) for c in saved for b in c.boxes)
    lines += ["", "[conf 구간별 박스 수] 저장한 이미지 / 추론한 모든 프레임"]
    for label in conf_bin_order():
        lines.append(f"  {label}: {saved_conf[label]} / {collected.conf_all[label]}")
    lines += ["", "[읽지 못한 파일]"]
    problems = ([(p, r) for p, r in collected.unreadable] + [(p, "파일 이름이 녹화 시작 시각 형식이 아님") for p in bad_names]
                + [(d, "카메라 폴더가 없음") for d in missing_dirs])
    lines += [f"  {p}: {r}" for p, r in problems] or ["  없음"]
    if failed:
        lines += ["", "[저장하지 못한 프레임] (2단계에서 같은 프레임을 다시 읽지 못함)"]
        lines += [f"  {c.camera} {kst_label(c.ts_ms)} {os.path.basename(c.path)}" for c in failed]
    return "\n".join(lines) + "\n"


# ---------- 실행 ----------

def parse_args(argv=None):
    """명령줄 옵션을 읽고 값을 검사한다."""
    ap = argparse.ArgumentParser(description="녹화본에서 오탐 후보·사람 프레임을 뽑아 라벨링용 데이터로 저장")
    ap.add_argument("--raw", required=True, help="녹화 폴더 (<raw>/<camera>/<시작 시각 UTC>.mp4)")
    ap.add_argument("--model", required=True, help="YOLO 가중치 경로")
    ap.add_argument("--out", required=True, help="출력 폴더 (비어 있어야 함)")
    ap.add_argument("--notes", help="시간 메모 CSV (camera,date,start,end,type,memo, 시각은 KST)")
    ap.add_argument("--cams", nargs="+", default=["cam3", "cam4"])
    ap.add_argument("--date", help="처리할 KST 날짜 (YYYY-MM-DD). 없으면 모두")
    # imgsz 기본값은 DetectionAdapter.IMGSZ와 같게 둔다. conf 기본값 0.10은 엔진 기본값(get_detection_conf)과 같지만
    # DETECTION_CONF 환경변수는 읽지 않는다: 엔진 임계값을 올려도 낮은 conf 후보를 계속 모으기 위함
    ap.add_argument("--every", type=float, default=2.0, help="추론 간격(초). 같은 자리 끊김 기준(2분) 때문에 120 이하")
    ap.add_argument("--imgsz", type=int, default=960)
    ap.add_argument("--conf", type=float, default=0.10, help="탐지 임계값 (엔진의 DETECTION_CONF 환경변수와 무관)")
    ap.add_argument("--max-per-reason", type=int, default=200,
                    help="카메라·날짜·사유별 최대 장수 (사유마다 따로 고른 뒤 합침)")
    ap.add_argument("--limit-minutes", type=float, help="파일마다 앞부분만 처리(시험용)")
    args = ap.parse_args(argv)
    if args.every <= 0:
        ap.error("--every는 0보다 커야 함")
    if args.every * 1000 > FIXED_MAX_GAP_MS:
        limit_s = FIXED_MAX_GAP_MS // 1000
        ap.error(f"--every({args.every:g}초)가 {limit_s}초보다 크면 같은 자리 박스가 항상 끊긴 것으로 계산돼 "
                 f"fixed를 판정할 수 없음. --every를 {limit_s}초 이하로 줄여 주세요")
    if args.max_per_reason < 1:
        ap.error("--max-per-reason은 1 이상이어야 함")
    if args.limit_minutes is not None and args.limit_minutes <= 0:
        ap.error("--limit-minutes는 0보다 커야 함")
    if args.date:
        try:
            datetime.strptime(args.date, "%Y-%m-%d")
        except ValueError:
            ap.error("--date는 YYYY-MM-DD 형식이어야 함")
    return args


def ensure_empty_out(out):
    """출력 폴더가 없거나 비어 있어야 한다. 아니면 덮어쓰지 않고 오류로 끝낸다."""
    if os.path.exists(out) and (not os.path.isdir(out) or os.listdir(out)):
        sys.exit(f"오류: 출력 폴더가 비어 있지 않음: {out} (덮어쓰지 않음, 다른 폴더를 쓰거나 비워 주세요)")


def main(argv=None, detector=None):
    """녹화본에서 후보를 모으고 고른 프레임을 저장한다. detector를 주면 모델 대신 쓴다(시험용)."""
    args = parse_args(argv)
    ensure_empty_out(args.out)
    if not os.path.isdir(args.raw):
        sys.exit(f"오류: 녹화 폴더가 없음: {args.raw}")
    if detector is None and not os.path.isfile(args.model):
        sys.exit(f"오류: 가중치 파일이 없음: {args.model}")
    try:
        notes = load_notes(args.notes) if args.notes else []
    except (OSError, ValueError) as e:
        sys.exit(f"오류: 시간 메모를 읽지 못함: {e}")

    videos, missing_dirs, bad_names = {}, [], []
    for cam in args.cams:
        if not os.path.isdir(os.path.join(args.raw, cam)):
            missing_dirs.append(os.path.join(args.raw, cam))
            continue
        items, bad = find_videos(args.raw, cam, args.date)
        videos[cam] = items
        bad_names += bad
    if not any(videos.values()):
        sys.exit("오류: 처리할 녹화 파일이 없음 (--raw, --cams, --date 확인)")

    every_ms = args.every * 1000
    limit_ms = args.limit_minutes * 60 * 1000 if args.limit_minutes else None
    detect = detector or make_detector(args.model, args.imgsz, args.conf)

    collected = collect_candidates(videos, detect, notes, every_ms, args.date, limit_ms)
    chosen, picked = select_candidates(collected.candidates, args.max_per_reason)
    names = assign_names(chosen)
    saved, failed = save_selected(chosen, names, args.out, every_ms, limit_ms)

    write_boxes_csv(os.path.join(args.out, "boxes.csv"), saved, names)
    args_text = [f"raw: {args.raw}", f"cams: {' '.join(args.cams)}", f"date: {args.date or '전체'}",
                 f"every: {args.every}초", f"imgsz: {args.imgsz}", f"conf: {args.conf}",
                 f"max-per-reason: {args.max_per_reason}", f"model: {os.path.basename(args.model)}",
                 f"notes: {os.path.basename(args.notes) if args.notes else '없음'} ({len(notes)}줄)"]
    if args.limit_minutes:
        args_text.append(f"limit-minutes: {args.limit_minutes} (시험용, 파일마다 앞부분만)")
    summary = build_summary(args_text, collected, picked, saved, failed, missing_dirs, bad_names)
    with open(os.path.join(args.out, "summary.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(summary)
    print(summary)
    print(f"→ {args.out} (이미지 {len(saved)}장)")


if __name__ == "__main__":
    main()
