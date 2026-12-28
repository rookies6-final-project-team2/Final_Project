"""extract_fp_candidates.py 단위·통합 테스트 (모델 없이 실행).

실행 (model/ 폴더에서): python -m pytest tests -q
통합 테스트는 OpenCV로 짧은 시험 영상을 만들어 가짜 탐지기로 전체 흐름을 돌린다.
"""
import ast
import csv
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

MODEL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(MODEL_DIR / "scripts"))
import extract_fp_candidates as fp  # noqa: E402

UTC = timezone.utc
KST = timezone(timedelta(hours=9))
MIN = 60 * 1000


def utc_ms(*args):
    """UTC 시각을 epoch ms로."""
    return int(datetime(*args, tzinfo=UTC).timestamp()) * 1000


def kst_ms(*args):
    """KST 시각을 epoch ms로."""
    return int(datetime(*args, tzinfo=KST).timestamp()) * 1000


def cand(ts_ms, reasons=("normal_conf",), camera="cam3", boxes=None, pool=None):
    """시험용 후보 한 장. pool을 주지 않으면 모든 사유가 후보 사유."""
    reasons = list(reasons)
    return fp.Candidate(camera, ts_ms, "x.mp4", ts_ms, 320, 240, boxes or [], reasons,
                        pool=list(reasons if pool is None else pool))


# ---------- 파일 이름 · KST ----------

def test_parse_start_ms_microseconds_become_milliseconds():
    start = fp.parse_start_ms("2026-12-28_00-32-58-114457.mp4")
    assert start == utc_ms(2026, 12, 28, 0, 32, 58) + 114
    assert fp.kst_label(start) == "2026-12-28 09:32:58.114"
    assert fp.kst_date_str(start) == "2026-12-28"


def test_utc_to_kst_changes_date():
    start = fp.parse_start_ms("2026-12-28_15-30-00-000000.mp4")
    assert fp.kst_date_str(start) == "2026-12-29"
    assert fp.kst_clock_str(start) == "003000"
    assert fp.kst_label(start) == "2026-12-29 00:30:00.000"


def test_frame_time_crosses_kst_midnight():
    # 14:59:59.900 UTC = 23:59:59.900 KST. 0.2초 뒤 프레임은 다음 날 00:00:00.100
    start = fp.parse_start_ms("2026-12-28_14-59-59-900000.mp4")
    assert fp.kst_label(start) == "2026-12-28 23:59:59.900"
    assert fp.kst_label(start + 200) == "2026-12-29 00:00:00.100"
    assert fp.kst_date_str(start + 200) == "2026-12-29"
    assert fp.kst_date_str(start + 90 * MIN) == "2026-12-29"


@pytest.mark.parametrize("name", [
    "cam3.mp4", "2026-12-28_00-32-58-11445.mp4", "2026-13-28_00-32-58-114457.mp4",
    "2026-12-28_00-32-58-114457.mp4.tmp", "2026-12-28_00-32-58.mp4", "x_2026-12-28_00-32-58-114457.mp4",
])
def test_parse_start_ms_rejects_other_names(name):
    assert fp.parse_start_ms(name) is None


def test_parse_start_ms_accepts_path_and_uppercase_extension():
    assert fp.parse_start_ms("D:/raw/cam3/2026-12-28_00-32-58-114457.MP4") == \
        utc_ms(2026, 12, 28, 0, 32, 58) + 114


def test_kst_day_range():
    start, end = fp.kst_day_range_ms("2026-12-28")
    assert start == utc_ms(2026, 12, 27, 15, 0, 0)
    assert end - start == 24 * 60 * MIN


def test_find_videos_filters_by_kst_date(tmp_path):
    cam = tmp_path / "cam3"
    cam.mkdir()
    for name in ("2026-12-27_20-00-00-000000.mp4",   # KST 12-28 05:00
                 "2026-12-28_01-00-00-000000.mp4",   # KST 12-28 10:00
                 "2026-12-28_20-00-00-000000.mp4",   # KST 12-29 05:00
                 "memo.txt", "foo.mp4"):
        (cam / name).write_bytes(b"x")
    names = lambda items: [Path(p).name[:19] for p, _ in items]  # noqa: E731

    everything, bad = fp.find_videos(str(tmp_path), "cam3")
    assert names(everything) == ["2026-12-27_20-00-00", "2026-12-28_01-00-00", "2026-12-28_20-00-00"]
    assert [Path(p).name for p in bad] == ["foo.mp4"]
    assert names(fp.find_videos(str(tmp_path), "cam3", "2026-12-28")[0]) == [
        "2026-12-27_20-00-00", "2026-12-28_01-00-00"]
    # 12-29: 10:00 KST에 시작한 파일은 길이를 모르므로 자정을 넘을 수 있다고 보고 남긴다
    assert names(fp.find_videos(str(tmp_path), "cam3", "2026-12-29")[0]) == [
        "2026-12-28_01-00-00", "2026-12-28_20-00-00"]
    assert fp.find_videos(str(tmp_path), "cam3", "2026-12-27")[0] == []


# ---------- 시간 메모 ----------

NOTES_CSV = """camera,date,start,end,type,memo
cam3,2026-12-28,10:00,10:30,empty,점심시간 교실 비움
cam3,2026-12-28,12:00:30,12:10,person,
cam4,2026-12-28,10:00,11:00,empty,
cam3,2026-12-28,23:59:50,23:59:57,object,상자
"""


def write_notes(tmp_path, text=NOTES_CSV):
    path = tmp_path / "notes.csv"
    path.write_text(text, encoding="utf-8-sig")  # 엑셀에서 저장한 BOM 있는 파일
    return str(path)


def test_load_notes_and_match_by_camera_and_time(tmp_path):
    notes = fp.load_notes(write_notes(tmp_path))
    assert len(notes) == 4
    assert notes[0].start_ms == utc_ms(2026, 12, 28, 1, 0, 0)  # 10:00 KST
    assert notes[0].memo == "점심시간 교실 비움"

    start = kst_ms(2026, 12, 28, 10, 0)
    assert fp.note_types_at(notes, "cam3", start) == {"empty"}              # 시작은 포함
    assert fp.note_types_at(notes, "cam3", start - 1) == set()
    assert fp.note_types_at(notes, "cam3", start + 30 * MIN - 1) == {"empty"}
    assert fp.note_types_at(notes, "cam3", start + 30 * MIN) == set()       # 끝은 포함하지 않음
    assert fp.note_types_at(notes, "cam4", start + 5 * MIN) == {"empty"}    # 카메라별로 따로
    assert fp.note_types_at(notes, "cam5", start + 5 * MIN) == set()
    assert fp.note_types_at(notes, "cam3", kst_ms(2026, 12, 28, 12, 0, 30)) == {"person"}
    assert fp.note_types_at(notes, "cam3", kst_ms(2026, 12, 29, 10, 15)) == set()  # 날짜가 다르면 없음


@pytest.mark.parametrize("row, message", [
    ("cam3,2026-12-28,10:00,10:30,nobody,", "type"),
    ("cam3,2026-12-28,10:30,10:00,empty,", "end가 start보다 늦어야"),
    ("cam3,2026-12-28,10:00,10:00,empty,", "end가 start보다 늦어야"),
    ("cam3,2026-12-28,25:00,26:00,empty,", "날짜·시각"),
    ("cam3,2026/12/28,10:00,10:30,empty,", "날짜·시각"),
    ("cam3,2026-12-28,10,10:30,empty,", "시각 형식"),
])
def test_load_notes_reports_bad_rows_with_line_number(tmp_path, row, message):
    path = write_notes(tmp_path, "camera,date,start,end,type,memo\n" + row + "\n")
    with pytest.raises(ValueError) as e:
        fp.load_notes(path)
    assert message in str(e.value)
    assert "2번째 줄" in str(e.value)


def test_load_notes_requires_columns(tmp_path):
    path = write_notes(tmp_path, "camera,date,start,end\ncam3,2026-12-28,10:00,10:30\n")
    with pytest.raises(ValueError, match="type"):
        fp.load_notes(path)


# ---------- IoU · 같은 장면 ----------

def test_iou_values():
    assert fp.iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert fp.iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
    assert fp.iou((0, 0, 10, 10), (10, 0, 20, 10)) == 0.0  # 변만 닿음
    assert fp.iou((0, 0, 10, 10), (5, 0, 15, 10)) == pytest.approx(1 / 3)
    assert fp.iou((0, 0, 10, 10, 0.9), (0, 0, 10, 7, 0.2)) == pytest.approx(0.7)  # conf 값은 무시
    assert fp.iou((0, 0, 0, 0), (0, 0, 0, 0)) == 0.0


def test_iou_many_matches_iou():
    boxes = np.array([[0, 0, 10, 10], [5, 0, 15, 10], [20, 20, 30, 30], [0, 0, 0, 0]], dtype=float)
    expected = [fp.iou(b, (0, 0, 10, 10)) for b in boxes]
    assert fp._iou_many(boxes, np.array([0, 0, 10, 10.0])).tolist() == pytest.approx(expected)


def test_same_scene():
    a = [(0, 0, 100, 100), (200, 0, 300, 100)]
    assert fp.same_scene(a, [(1, 0, 101, 100), (200, 1, 300, 101)])
    assert fp.same_scene(a, [(200, 1, 300, 101), (1, 0, 101, 100)])           # 순서가 달라도 같음
    assert not fp.same_scene(a, [(1, 0, 101, 100)])                            # 박스 수가 다름
    assert not fp.same_scene(a, [(1, 0, 101, 100), (230, 0, 330, 100)])        # 한 박스가 많이 움직임
    assert fp.same_scene([], [])                                               # 빈 장면끼리는 같음
    assert not fp.same_scene([(0, 0, 10, 10)], [])
    # 한 박스가 두 박스와 동시에 짝지어지면 안 됨
    assert not fp.same_scene([(0, 0, 100, 100), (2, 0, 102, 100)], [(1, 0, 101, 100), (500, 0, 600, 100)])


# ---------- 저장 사유 ----------

def box(conf, x=0):
    """시험용 박스 한 개."""
    return (x, 0, x + 50, 100, conf)


def frame_reasons(boxes, empty_time=False, fixed_flags=None):
    """박스 목록 → (box_reason 목록, 프레임 사유 목록)."""
    box_reasons = fp.classify_boxes(boxes, fixed_flags or [False] * len(boxes))
    return box_reasons, fp.decide_reasons(boxes, empty_time, box_reasons)


def test_classify_boxes_boundaries():
    flags = [False] * 6
    boxes = [box(0.0999), box(0.10), box(0.2999), box(0.30), box(0.50), box(0.99)]
    assert fp.classify_boxes(boxes, flags) == ["", "low_conf", "low_conf", "normal_conf", "normal_conf", "normal_conf"]


def test_fixed_box_is_excluded_from_conf_reasons():
    boxes = [box(0.95), box(0.15, x=100), box(0.60, x=200)]
    assert fp.classify_boxes(boxes, [True, False, False]) == ["fixed", "low_conf", "normal_conf"]
    # conf가 높아도 낮아도 fixed 박스는 low_conf·normal_conf로 세지 않는다
    assert frame_reasons([box(0.95)], fixed_flags=[True])[1] == ["fixed"]
    assert frame_reasons([box(0.12)], fixed_flags=[True])[1] == ["fixed"]


def test_frame_reasons_are_all_recorded_in_order():
    boxes = [box(0.90), box(0.15, x=100), box(0.60, x=200)]
    assert frame_reasons(boxes, True, [True, False, False])[1] == ["empty_box", "fixed", "low_conf", "normal_conf"]
    assert frame_reasons(boxes, False, [False, True, False])[1] == ["fixed", "normal_conf"]
    assert frame_reasons([], True)[1] == ["background"]
    assert frame_reasons([], False)[1] == []
    assert frame_reasons([box(0.9)], True)[1] == ["empty_box", "normal_conf"]       # 빈 시간대 여부는 reasons에 남음
    assert frame_reasons([box(0.9), box(0.1, x=100)], False)[1] == ["low_conf", "normal_conf"]


def test_every_frame_with_a_box_at_or_above_0_10_has_a_box_reason():
    # (가) conf 0.10 이상인 박스가 있는 프레임은 fixed · low_conf · normal_conf 중 하나 이상에 들어간다
    import random
    rng = random.Random(0)
    for _ in range(2000):
        n = rng.randint(0, 5)
        boxes = [box(rng.choice([0.05, 0.0999, 0.10, 0.15, 0.2999, 0.30, 0.45, 0.80, 1.0]), x=i * 60) for i in range(n)]
        flags = [rng.random() < 0.4 for _ in boxes]
        empty_time = rng.random() < 0.3
        box_reasons, reasons = frame_reasons(boxes, empty_time, flags)
        if any(b[4] >= 0.10 for b in boxes):
            assert set(reasons) & {"fixed", "low_conf", "normal_conf"}, (boxes, flags, reasons)
        for b, is_fixed, r in zip(boxes, flags, box_reasons):     # 박스마다 정확히 하나
            if is_fixed:
                assert r == "fixed"
            elif b[4] >= 0.30:
                assert r == "normal_conf"
            elif b[4] >= 0.10:
                assert r == "low_conf"
            else:
                assert r == ""
        if not boxes and not empty_time:
            assert reasons == []


# ---------- 같은 위치(fixed) ----------

def test_fixed_needs_30_minutes_between_same_position():
    memory = fp.FixedMemory()
    b = (100, 100, 200, 300)
    assert memory.check(b, 0) is False                       # 처음 본 위치
    assert memory.check(b, 29 * MIN + 59_999) is False
    assert memory.check(b, 30 * MIN) is True                 # 정확히 30분
    assert memory.check((300, 100, 400, 300), 40 * MIN) is False   # 다른 위치(IoU 0)는 새 위치
    assert memory.check((300, 100, 400, 300), 80 * MIN) is True


def test_fixed_iou_threshold_is_inclusive():
    memory = fp.FixedMemory()
    memory.check((0, 0, 10, 10), 0)
    assert memory.check((0, 0, 10, 7), 31 * MIN) is True     # IoU 0.7
    memory2 = fp.FixedMemory()
    memory2.check((0, 0, 10, 10), 0)
    assert memory2.check((0, 0, 10, 6.9), 31 * MIN) is False  # IoU 0.69는 다른 위치


def test_fixed_does_not_chain_small_drifts():
    memory = fp.FixedMemory()
    a, b = (0, 0, 100, 100), (10, 0, 110, 100)               # IoU 0.82
    assert memory.check(a, 0) is False
    assert memory.check(b, 20 * MIN) is False                # a와 같은 위치지만 20분이라 아직 아님
    assert memory.check(b, 31 * MIN) is True                 # 처음 본 위치(a)는 그대로라 31분 전과 이어짐


def test_fixed_memory_grows_past_initial_capacity():
    memory = fp.FixedMemory()
    for i in range(600):
        assert memory.check((i * 100, 0, i * 100 + 50, 50), i) is False
    assert memory._n == 600
    assert memory.check((0, 0, 50, 50), 31 * MIN) is True


# ---------- 5분 중복 제거 ----------

def test_dedup_same_scene_within_5_minutes():
    d = fp.SceneDeduper()
    scene = [(0, 0, 100, 100, 0.9)]
    assert d.keep("cam3", "normal_conf", 0, scene) is True
    assert d.keep("cam3", "normal_conf", 60_000, [(1, 0, 101, 100, 0.9)]) is False          # 같은 장면
    assert d.keep("cam3", "normal_conf", 5 * MIN - 1, scene) is False
    assert d.keep("cam3", "normal_conf", 5 * MIN, scene) is True                            # 5분이 되면 다시 남김


def test_dedup_changed_scene_is_kept_and_becomes_the_previous_scene():
    d = fp.SceneDeduper()
    assert d.keep("cam3", "normal_conf", 0, [(0, 0, 100, 100, 0.9)]) is True
    assert d.keep("cam3", "normal_conf", 10_000, [(300, 0, 400, 100, 0.9)]) is True          # 박스가 움직임
    assert d.keep("cam3", "normal_conf", 20_000, [(300, 0, 400, 100, 0.8)]) is False         # 방금 남긴 장면과 같음
    assert d.keep("cam3", "normal_conf", 30_000, [(0, 0, 100, 100, 0.9), (300, 0, 400, 100, 0.9)]) is True  # 박스 수 다름


def test_dedup_is_per_camera_and_reason():
    d = fp.SceneDeduper()
    scene = [(0, 0, 100, 100, 0.9)]
    assert d.keep("cam3", "normal_conf", 0, scene) is True
    assert d.keep("cam4", "normal_conf", 1000, scene) is True
    assert d.keep("cam3", "low_conf", 1000, scene) is True
    assert d.keep("cam3", "normal_conf", 1000, scene) is False


def test_dedup_background_keeps_one_per_5_minutes():
    d = fp.SceneDeduper()
    assert d.keep("cam3", "background", 0, []) is True
    assert d.keep("cam3", "background", 4 * MIN, []) is False
    assert d.keep("cam3", "background", 5 * MIN, []) is True
    assert d.keep("cam4", "background", 5 * MIN, []) is True


# ---------- 고르게 고르기 ----------

def test_evenly_spaced():
    assert fp.evenly_spaced(list(range(10)), 5) == [1, 3, 5, 7, 9]
    assert fp.evenly_spaced(list(range(10)), 1) == [5]
    assert fp.evenly_spaced(list(range(3)), 5) == [0, 1, 2]
    assert fp.evenly_spaced(list(range(3)), 0) == []


def test_pick_spread_covers_all_hours_instead_of_only_the_first():
    base = kst_ms(2026, 12, 28, 9, 0)
    cands = ([cand(base + i * 10_000) for i in range(200)]                       # 9시 200장
             + [cand(base + 60 * MIN + i * 10_000) for i in range(50)]           # 10시 50장
             + [cand(base + 120 * MIN + i * 10_000) for i in range(5)])          # 11시 5장
    picked = fp.pick_spread(cands, 60)
    assert len(picked) == 60
    assert [c.ts_ms for c in picked] == sorted(c.ts_ms for c in picked)
    by_hour = Counter(c.hour for c in picked)
    assert by_hour[11] == 5                      # 적은 시간대는 전부
    assert by_hour[9] == 28 and by_hour[10] == 27  # 남는 몫은 나머지에 나눔
    assert max(c.ts_ms for c in picked if c.hour == 9) > base + 30 * 60_000 // 2   # 9시 안에서도 앞쪽에만 몰리지 않음


def test_pick_spread_returns_everything_when_under_limit():
    cands = [cand(kst_ms(2026, 12, 28, 9, 0) + i) for i in range(5)]
    assert fp.pick_spread(cands, 5) == cands
    assert fp.pick_spread(cands, 200) == cands


def test_select_limits_each_reason_separately_per_camera_and_date():
    base = kst_ms(2026, 12, 28, 9, 0)
    cands = []
    for camera in ("cam3", "cam4"):
        cands += [cand(base + i * 1000, camera=camera) for i in range(5)]
    cands += [cand(base + 24 * 60 * MIN + i * 1000) for i in range(5)]            # 다음 날 cam3
    # 사유가 둘이면 두 사유의 후보 전체에 모두 들어간다 (첫 번째 사유로만 세지 않음)
    cands += [cand(base + 500 + i * 1000, ("empty_box", "normal_conf")) for i in range(5)]
    chosen, picked = fp.select_candidates(cands, 2)
    assert {key: len(items) for key, items in picked.items()} == {
        ("cam3", "2026-12-28", "normal_conf"): 2,      # 일반 5장 + 두 사유 5장 = 후보 10장 중 2장
        ("cam3", "2026-12-28", "empty_box"): 2,
        ("cam4", "2026-12-28", "normal_conf"): 2,
        ("cam3", "2026-12-29", "normal_conf"): 2,
    }
    assert [(c.camera, c.ts_ms) for c in chosen] == sorted((c.camera, c.ts_ms) for c in chosen)
    assert len({id(c) for c in chosen}) == len(chosen)


def test_select_saves_an_image_picked_by_several_reasons_once():
    base = kst_ms(2026, 12, 28, 9, 0)
    both = [cand(base + i * 60_000, ("low_conf", "normal_conf")) for i in range(3)]   # 두 사유 모두 같은 3장
    chosen, picked = fp.select_candidates(both, 2)
    low, normal = picked[("cam3", "2026-12-28", "low_conf")], picked[("cam3", "2026-12-28", "normal_conf")]
    assert len(low) == len(normal) == 2
    assert [id(c) for c in low] == [id(c) for c in normal]       # 같은 규칙으로 고르므로 같은 2장
    assert len(chosen) == 2                                      # 합치면 2장(4번이 아니라)


def test_select_picks_each_reason_from_its_own_whole_pool():
    # fixed 후보가 아주 많아도 low_conf 후보는 따로 고른다 (첫 번째 사유가 fixed여도 low_conf 몫이 줄지 않음)
    base = kst_ms(2026, 12, 28, 9, 0)
    fixed_only = [cand(base + i * 1000, ("fixed",)) for i in range(50)]
    fixed_and_low = [cand(base + 100_000 + i * 1000, ("fixed", "low_conf")) for i in range(10)]
    chosen, picked = fp.select_candidates(fixed_only + fixed_and_low, 5)
    assert len(picked[("cam3", "2026-12-28", "fixed")]) == 5
    assert len(picked[("cam3", "2026-12-28", "low_conf")]) == 5
    assert all("low_conf" in c.reasons for c in picked[("cam3", "2026-12-28", "low_conf")])


def test_select_ignores_reasons_removed_by_dedup():
    base = kst_ms(2026, 12, 28, 9, 0)
    only_fixed_in_pool = cand(base, ("fixed", "low_conf"), pool=["fixed"])   # low_conf는 5분 중복이라 후보에서 빠짐
    chosen, picked = fp.select_candidates([only_fixed_in_pool], 5)
    assert list(picked) == [("cam3", "2026-12-28", "fixed")]
    assert chosen == [only_fixed_in_pool]
    assert fp.select_candidates([cand(base, ("low_conf",), pool=[])], 5) == ([], {})


# ---------- 이름 · 라벨 · CSV ----------

def test_assign_names_and_second_collisions():
    t = kst_ms(2026, 12, 28, 9, 32, 58)
    cands = [cand(t + 100), cand(t + 600), cand(t + 600, camera="cam4"), cand(t + 3000)]
    names = fp.assign_names(cands)
    assert [names[id(c)] for c in cands] == [
        "cam3_2026-12-28_093258", "cam3_2026-12-28_093258_600", "cam4_2026-12-28_093258",
        "cam3_2026-12-28_093301"]


def test_yolo_label_lines():
    assert fp.yolo_label_lines([(100, 50, 300, 250, 0.9)], 400, 500) == [
        "0 0.500000 0.300000 0.500000 0.400000"]
    assert fp.yolo_label_lines([(-20, -10, 40, 30, 0.5)], 100, 100) == ["0 0.200000 0.150000 0.400000 0.300000"]
    assert fp.yolo_label_lines([(10, 10, 10, 50, 0.5), (500, 0, 600, 10, 0.5)], 100, 100) == []
    assert fp.yolo_label_lines([], 100, 100) == []


def test_conf_bins():
    assert fp.conf_bin(0.05) == "0.10 미만"
    assert fp.conf_bin(0.10) == "0.10~0.20"
    assert fp.conf_bin(0.2999) == "0.20~0.30"
    assert fp.conf_bin(0.90) == "0.90 이상"
    assert fp.conf_bin_order() == ["0.10 미만", "0.10~0.20", "0.20~0.30", "0.30~0.50", "0.50~0.70",
                                   "0.70~0.90", "0.90 이상"]


def test_boxes_csv_columns_and_rows(tmp_path):
    boxes = [(10.0, 20.0, 60.0, 220.0, 0.876), (100.0, 100.0, 150.0, 190.0, 0.12), (300.0, 50.0, 340.0, 150.0, 0.95)]
    box_reasons = fp.classify_boxes(boxes, [False, False, True])
    reasons = fp.decide_reasons(boxes, True, box_reasons)           # 빈 시간대 사유는 reasons에만 남음
    c = fp.Candidate("cam3", kst_ms(2026, 12, 28, 9, 32, 58) + 114, "x.mp4", 0, 1280, 720,
                     boxes, reasons, box_reasons, list(reasons))
    names = fp.assign_names([c])
    path = tmp_path / "boxes.csv"
    fp.write_boxes_csv(str(path), [c], names)
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    assert rows[0] == ["image", "camera", "time_kst", "reasons", "box_index", "box_reason", "conf",
                       "x1", "y1", "x2", "y2", "box_height", "verdict", "fp_type"]
    assert rows[1] == ["cam3_2026-12-28_093258.jpg", "cam3", "2026-12-28 09:32:58.114",
                       "empty_box;fixed;low_conf;normal_conf", "0", "normal_conf",
                       "0.876", "10.0", "20.0", "60.0", "220.0", "200.0", "", ""]
    assert [r[4:7] for r in rows[2:]] == [["1", "low_conf", "0.120"], ["2", "fixed", "0.950"]]
    assert all(r[-2:] == ["", ""] for r in rows[1:])
    assert len(rows) == 4


# ---------- 명령줄 ----------

ADAPTER_PATH = MODEL_DIR.parent / "engine" / "app" / "detection_adapter.py"
SCRIPT_PATH = MODEL_DIR / "scripts" / "extract_fp_candidates.py"


def adapter_tree():
    """엔진 DetectionAdapter 소스를 구문 트리로 읽는다(ultralytics를 불러오지 않음)."""
    return ast.parse(ADAPTER_PATH.read_text(encoding="utf-8"))


def engine_get_detection_conf():
    """엔진의 get_detection_conf 함수만 꺼내 실행 가능한 함수로 만든다(어댑터 모듈은 불러오지 않음)."""
    func = next((n for n in adapter_tree().body
                 if isinstance(n, ast.FunctionDef) and n.name == "get_detection_conf"), None)
    if func is None:
        pytest.fail(f"{ADAPTER_PATH}에 get_detection_conf가 없음. engine이 develop 최신인지 확인 "
                    "(git pull --rebase origin develop)")
    namespace = {"os": os, "json": json, "re": re}  # 함수가 쓰는 표준 라이브러리만 준다
    module = ast.Module(body=[func], type_ignores=[])
    exec(compile(module, str(ADAPTER_PATH), "exec"), namespace)
    return namespace["get_detection_conf"]


def test_defaults_match_detection_adapter(monkeypatch):
    # 이 PC의 환경변수에 영향을 받지 않도록 엔진 임계값 환경변수를 모두 지운 상태로 비교한다
    monkeypatch.delenv("DETECTION_CONF", raising=False)
    monkeypatch.delenv("DETECTION_CONF_OVERRIDES", raising=False)
    cls = next(n for n in ast.walk(adapter_tree()) if isinstance(n, ast.ClassDef) and n.name == "DetectionAdapter")
    consts = {t.id: ast.literal_eval(n.value) for n in cls.body if isinstance(n, ast.Assign)
              for t in n.targets if isinstance(t, ast.Name)}
    args = fp.parse_args(["--raw", "r", "--model", "m", "--out", "o"])
    assert args.imgsz == consts["IMGSZ"] == 960
    assert args.conf == engine_get_detection_conf()("cam3") == 0.10     # 환경변수가 없을 때 엔진 기본값
    assert (args.cams, args.every, args.max_per_reason, args.limit_minutes, args.date, args.notes) == (
        ["cam3", "cam4"], 2.0, 200, None, None, None)


def test_conf_default_ignores_detection_conf_env(monkeypatch):
    # 엔진 임계값을 올려도 수집 스크립트는 낮은 conf 후보를 계속 모은다
    get_conf = engine_get_detection_conf()
    monkeypatch.setenv("DETECTION_CONF", "0.45")
    monkeypatch.setenv("DETECTION_CONF_OVERRIDES", '{"cam3": 0.6}')
    assert get_conf("cam3") == 0.6 and get_conf("cam4") == 0.45     # 엔진은 환경변수를 따라 바뀜
    args = fp.parse_args(["--raw", "r", "--model", "m", "--out", "o"])
    assert args.conf == 0.10
    assert fp.parse_args(["--raw", "r", "--model", "m", "--out", "o", "--conf", "0.2"]).conf == 0.2   # 직접 지정은 그대로


def test_script_never_reads_environment_variables():
    tree = ast.parse(SCRIPT_PATH.read_text(encoding="utf-8"))
    attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr in ("getenv", "environ", "environb")}
    from_os = [a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == "os"
               for a in n.names if a.name in ("getenv", "environ", "environb")]
    assert not attrs and not from_os, f"환경변수를 읽는 코드가 있음: {sorted(attrs | set(from_os))}"


def test_engine_box_filter_is_loaded_from_engine_folder():
    keep = fp._load_nested_keep_indices()
    # 큰 박스 안의 좁은 박스는 conf가 낮으면 버려짐 (engine/tests/test_box_filter.py와 같은 규칙)
    assert keep([[0, 0, 100, 200], [10, 10, 40, 190]], [0.9, 0.3]) == [0]
    assert keep([[0, 0, 100, 200], [300, 0, 400, 200]], [0.9, 0.3]) == [0, 1]


def test_non_empty_out_dir_is_an_error_and_untouched(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep.txt").write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        fp.main(["--raw", str(tmp_path), "--model", "m.pt", "--out", str(out)], detector=lambda f: [])
    assert "비어 있지 않음" in str(e.value)
    assert [p.name for p in out.iterdir()] == ["keep.txt"]


@pytest.mark.parametrize("extra", [["--every", "0"], ["--max-per-reason", "0"], ["--limit-minutes", "0"],
                                   ["--date", "2026/12/28"]])
def test_bad_options_are_rejected(tmp_path, extra):
    with pytest.raises(SystemExit) as e:
        fp.parse_args(["--raw", "r", "--model", "m", "--out", str(tmp_path / "o")] + extra)
    assert e.value.code == 2


# ---------- 시험 영상으로 전체 흐름 ----------

def write_blocks(path, grays, fps=5, block_s=1, size=(320, 240)):
    """구간마다 단색 프레임인 시험 영상을 만든다(구간 하나 = block_s초)."""
    import cv2
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    for gray in grays:
        for _ in range(fps * block_s):
            writer.write(np.full((size[1], size[0], 3), gray, np.uint8))
    writer.release()
    probe = cv2.VideoCapture(str(path))
    readable = probe.isOpened() and probe.grab()
    probe.release()
    if not readable:
        pytest.skip("이 환경의 OpenCV로 시험 영상을 만들 수 없음")


def read_boxes(out):
    with open(out / "boxes.csv", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def section(text, title):
    """summary.txt에서 '[title]'로 시작하는 구역의 다음 줄들(빈 줄이나 다음 구역 전까지)."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(f"[{title}]")) + 1
    body = []
    for line in lines[start:]:
        if not line.strip() or line.startswith("["):
            break
        body.append(line.strip())
    return body


# 샘플 k(2초 간격)마다 가짜 탐지기가 돌려줄 박스 (x1, y1, x2, y2, conf)
FAKE = {
    0: [],
    1: [(50, 50, 100, 200, 0.90)],
    2: [],
    3: [(60, 60, 110, 210, 0.20)],
    4: [(70, 70, 120, 220, 0.35)],
    5: [(50, 50, 100, 200, 0.95)],
    6: [(50, 50, 100, 200, 0.95)],
    7: [(50, 50, 100, 200, 0.95), (200, 100, 250, 230, 0.12)],
    8: [],
    9: [(50, 50, 100, 200, 0.55)],
}
# 영상 시작 14:59:50 UTC = 23:59:50 KST. 샘플은 23:59:50, :52, :54, :56, :58, 00:00:00(다음 날), :02, :04, :06, :08
# 메모: 23:59:50~23:59:57 empty → 샘플 0~3이 empty 시간
# 기대: 후보 = 0(background) 1(empty_box+normal) 3(empty_box+low) 4(normal) 5(normal) 7(low+normal) 9(normal),
#       2는 background 5분 중복, 6은 normal 중복, 8은 사유 없음


def gray_of(k):
    """샘플 k가 속한 2초 구간의 단색 밝기."""
    return 20 + 20 * k


def fake_detector(frame):
    """프레임 밝기로 샘플 번호를 알아내 FAKE의 박스를 돌려준다(모델 대신)."""
    k = int(round((float(frame.mean()) - 20) / 20))
    return list(FAKE[min(max(k, 0), 9)])


@pytest.fixture(scope="module")
def raw_dir(tmp_path_factory):
    pytest.importorskip("cv2")
    raw = tmp_path_factory.mktemp("raw")
    cam = raw / "cam3"
    cam.mkdir()
    write_blocks(cam / "2026-12-28_14-59-50-000000.mp4", [gray_of(k) for k in range(10)], block_s=2)
    (cam / "2026-12-28_16-00-00-000000.mp4").write_bytes(b"not a video")   # 읽을 수 없는 파일
    (cam / "foo.mp4").write_bytes(b"x")                                      # 이름 형식이 다른 파일
    return raw


@pytest.fixture(scope="module")
def notes_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("notes") / "notes.csv"
    path.write_text(
        "camera,date,start,end,type,memo\n"
        "cam3,2026-12-28,23:59:50,23:59:57,empty,교실 비움\n"
        "cam3,2026-12-28,23:59:57,23:59:59,object,상자\n", encoding="utf-8-sig")
    return str(path)


def run_main(raw_dir, notes_path, out, *extra):
    fp.main(["--raw", str(raw_dir), "--model", "unused.pt", "--out", str(out), "--notes", notes_path, *extra],
            detector=fake_detector)
    return out


def test_end_to_end_outputs(raw_dir, notes_path, tmp_path):
    out = tmp_path / "out"
    out.mkdir()  # 비어 있는 폴더는 괜찮음
    run_main(raw_dir, notes_path, out)

    images = sorted(p.stem for p in (out / "images").glob("*.jpg"))
    assert images == ["cam3_2026-12-28_235950", "cam3_2026-12-28_235952", "cam3_2026-12-28_235956",
                      "cam3_2026-12-28_235958", "cam3_2026-12-29_000000", "cam3_2026-12-29_000004",
                      "cam3_2026-12-29_000008"]
    assert sorted(p.stem for p in (out / "labels").glob("*.txt")) == images
    assert sorted(p.stem for p in (out / "preview").glob("*.jpg")) == images

    # 이미지는 원본 해상도·박스 없음, preview에는 박스가 그려짐
    import cv2
    img = cv2.imdecode(np.fromfile(out / "images" / "cam3_2026-12-29_000004.jpg", np.uint8), cv2.IMREAD_COLOR)
    prev = cv2.imdecode(np.fromfile(out / "preview" / "cam3_2026-12-29_000004.jpg", np.uint8), cv2.IMREAD_COLOR)
    assert img.shape == (240, 320, 3) == prev.shape

    def green(a):  # JPEG로 색이 번져도 초록이 두드러진 픽셀 수
        a = a.astype(int)
        return int(((a[..., 1] - np.maximum(a[..., 0], a[..., 2])) > 40).sum())
    assert green(img) == 0 and green(prev) > 50
    assert abs(float(img.mean()) - gray_of(7)) < 5   # 샘플 7(00:00:04)의 프레임

    # 라벨: 박스 수만큼 줄, 박스가 없으면 빈 파일, conf 없음
    assert (out / "labels" / "cam3_2026-12-28_235950.txt").read_text(encoding="utf-8") == ""
    lines = (out / "labels" / "cam3_2026-12-29_000004.txt").read_text(encoding="utf-8").splitlines()
    assert lines == ["0 0.234375 0.520833 0.156250 0.625000", "0 0.703125 0.687500 0.156250 0.541667"]

    rows = read_boxes(out)
    assert [(r["image"][5:], r["box_index"], r["box_reason"], r["reasons"]) for r in rows] == [
        ("2026-12-28_235952.jpg", "0", "normal_conf", "empty_box;normal_conf"),   # 빈 시간대 여부는 reasons에
        ("2026-12-28_235956.jpg", "0", "low_conf", "empty_box;low_conf"),
        ("2026-12-28_235958.jpg", "0", "normal_conf", "normal_conf"),            # conf 0.35도 이제 뽑힘
        ("2026-12-29_000000.jpg", "0", "normal_conf", "normal_conf"),
        ("2026-12-29_000004.jpg", "0", "normal_conf", "low_conf;normal_conf"),
        ("2026-12-29_000004.jpg", "1", "low_conf", "low_conf;normal_conf"),
        ("2026-12-29_000008.jpg", "0", "normal_conf", "normal_conf"),
    ]   # 박스가 없는 background 이미지는 줄이 없음
    assert rows[0]["time_kst"] == "2026-12-28 23:59:52.000"
    assert (rows[0]["conf"], rows[0]["x1"], rows[0]["y2"], rows[0]["box_height"]) == ("0.900", "50.0", "200.0", "150.0")
    assert all(r["verdict"] == "" and r["fp_type"] == "" for r in rows)


def test_end_to_end_summary(raw_dir, notes_path, tmp_path):
    out = run_main(raw_dir, notes_path, tmp_path / "out")
    text = (out / "summary.txt").read_text(encoding="utf-8")

    by_reason = section(text, "카메라·날짜·사유별 장수")
    assert "한 이미지가 여러 사유에 셀 수 있어" in by_reason[0]
    assert by_reason[1:] == [                                    # 사유 순서: empty_box, fixed, low_conf, normal_conf, background
        "cam3 2026-12-28 empty_box: 2장 / 2장", "cam3 2026-12-28 low_conf: 1장 / 1장",
        "cam3 2026-12-28 normal_conf: 2장 / 2장", "cam3 2026-12-28 background: 1장 / 1장",
        "cam3 2026-12-29 low_conf: 1장 / 1장", "cam3 2026-12-29 normal_conf: 3장 / 3장"]
    assert section(text, "중복 없는 저장 이미지") == [
        "cam3 2026-12-28: 4장", "cam3 2026-12-29: 3장", "전체: 7장 (사유별 선택 장수의 합 10장)"]
    assert section(text, "추론한 프레임 수") == ["cam3 2026-12-28: 5장", "cam3 2026-12-29: 5장"]
    for line in ("0.10~0.20: 1 / 1", "0.20~0.30: 1 / 1", "0.30~0.50: 1 / 1", "0.50~0.70: 1 / 1", "0.90 이상: 3 / 4"):
        assert line in text, line
    assert "2026-12-28_16-00-00-000000.mp4: 열 수 없음" in text
    assert "foo.mp4: 파일 이름이 녹화 시작 시각 형식이 아님" in text
    assert "cam4: 카메라 폴더가 없음" in text
    assert "(후보 없음)" not in text


def test_end_to_end_date_filter(raw_dir, notes_path, tmp_path):
    out = run_main(raw_dir, notes_path, tmp_path / "out", "--date", "2026-12-29")
    assert sorted(p.stem for p in (out / "images").glob("*.jpg")) == [
        "cam3_2026-12-29_000000", "cam3_2026-12-29_000004", "cam3_2026-12-29_000008"]
    text = (out / "summary.txt").read_text(encoding="utf-8")
    by_reason = section(text, "카메라·날짜·사유별 장수")
    assert all("2026-12-29" in line for line in by_reason[1:]) and "2026-12-28" not in "".join(by_reason)


def test_end_to_end_date_without_files_is_an_error(raw_dir, notes_path, tmp_path):
    with pytest.raises(SystemExit) as e:
        run_main(raw_dir, notes_path, tmp_path / "out", "--date", "2026-12-27")
    assert "처리할 녹화 파일이 없음" in str(e.value)
    assert not (tmp_path / "out").exists()


def test_end_to_end_limit_minutes_reads_only_the_start(raw_dir, notes_path, tmp_path):
    out = run_main(raw_dir, notes_path, tmp_path / "out", "--limit-minutes", "0.11")   # 6.6초
    assert sorted(p.stem for p in (out / "images").glob("*.jpg")) == [
        "cam3_2026-12-28_235950", "cam3_2026-12-28_235952", "cam3_2026-12-28_235956"]
    assert "limit-minutes" in (out / "summary.txt").read_text(encoding="utf-8")


def test_end_to_end_max_per_reason_is_applied_per_reason_then_merged(raw_dir, notes_path, tmp_path):
    out = run_main(raw_dir, notes_path, tmp_path / "out", "--max-per-reason", "1")
    # 12-28: background 0, empty_box 3, low_conf 3, normal_conf 4 / 12-29: low_conf 7, normal_conf 7 → 합치면 4장
    assert sorted(p.stem for p in (out / "images").glob("*.jpg")) == [
        "cam3_2026-12-28_235950", "cam3_2026-12-28_235956", "cam3_2026-12-28_235958", "cam3_2026-12-29_000004"]
    text = (out / "summary.txt").read_text(encoding="utf-8")
    assert "cam3 2026-12-28 empty_box: 1장 / 2장" in text
    assert "cam3 2026-12-28 low_conf: 1장 / 1장" in text      # 같은 이미지(샘플 3)가 empty_box와 low_conf에 모두 셈
    assert "cam3 2026-12-29 normal_conf: 1장 / 3장" in text
    assert section(text, "중복 없는 저장 이미지")[-1] == "전체: 4장 (사유별 선택 장수의 합 6장)"


def test_end_to_end_without_notes_has_no_empty_reasons(raw_dir, tmp_path):
    out = tmp_path / "out"
    fp.main(["--raw", str(raw_dir), "--model", "unused.pt", "--out", str(out)], detector=fake_detector)
    reasons = {r for row in read_boxes(out) for r in row["reasons"].split(";")}
    assert reasons == {"low_conf", "normal_conf"}
    text = (out / "summary.txt").read_text(encoding="utf-8")
    assert "background" not in text and "empty_box" not in text.split("[추론한 프레임 수]")[0]


# ---------- 고정 박스가 모든 프레임에 있는 영상 ----------

FIXED_BOX = (100, 50, 160, 200, 0.90)    # 두 번째 파일(1시간 뒤)부터 fixed
LOW1 = (200, 100, 250, 230, 0.15)
LOW2 = (30, 120, 80, 230, 0.18)
MID = (200, 100, 250, 230, 0.45)         # LOW1과 같은 위치지만 3초 뒤라 fixed가 아니고 conf는 0.30 이상
FIXED_SEQ = {
    **{("A", k): [FIXED_BOX] for k in range(6)},
    ("B", 0): [FIXED_BOX],
    ("B", 1): [FIXED_BOX, LOW1],
    ("B", 2): [FIXED_BOX],
    ("B", 3): [FIXED_BOX, LOW2],
    ("B", 4): [FIXED_BOX, MID],
    ("B", 5): [FIXED_BOX],
}
# 파일 A: 09:00:00 KST부터 6초(샘플 6개), 파일 B: 10:00:00 KST부터 6초. 샘플 간격 1초


def fixed_detector(frame):
    """파일 A(밝기 20~120)와 B(140~240)의 샘플 번호를 밝기로 알아내 FIXED_SEQ의 박스를 돌려준다."""
    g = float(frame.mean())
    key = ("A", round((g - 20) / 20)) if g < 130 else ("B", round((g - 140) / 20))
    return list(FIXED_SEQ[(key[0], min(max(key[1], 0), 5))])


@pytest.fixture(scope="module")
def fixed_raw(tmp_path_factory):
    pytest.importorskip("cv2")
    raw = tmp_path_factory.mktemp("fixed_raw")
    cam = raw / "cam3"
    cam.mkdir()
    write_blocks(cam / "2026-12-28_00-00-00-000000.mp4", [20 + 20 * k for k in range(6)])
    write_blocks(cam / "2026-12-28_01-00-00-000000.mp4", [140 + 20 * k for k in range(6)])
    return raw


def test_fixed_box_in_every_frame_does_not_hide_low_conf_boxes_elsewhere(fixed_raw):
    # (나) 고정 박스가 모든 프레임에 있어도 다른 위치의 low_conf 박스가 있는 프레임은 low_conf로 따로 뽑힌다
    videos = {"cam3": fp.find_videos(str(fixed_raw), "cam3")[0]}
    collected = fp.collect_candidates(videos, fixed_detector, [], 1000.0, log=lambda *_: None)
    by_time = {fp.kst_clock_str(c.ts_ms): c for c in collected.candidates}

    assert sorted(by_time) == ["090000", "100000", "100001", "100002", "100003", "100004", "100005"]
    assert by_time["090000"].reasons == ["normal_conf"]          # 첫 파일에서는 아직 fixed가 아님
    assert by_time["100000"].box_reasons == ["fixed"] and by_time["100000"].reasons == ["fixed"]
    for name in ("100001", "100003"):                             # 고정 박스 + 낮은 conf 박스
        c = by_time[name]
        assert c.box_reasons == ["fixed", "low_conf"]
        assert c.reasons == ["fixed", "low_conf"]
        assert c.pool == ["fixed", "low_conf"]                    # fixed와 별개로 low_conf 후보에도 들어감
    assert by_time["100004"].box_reasons == ["fixed", "normal_conf"]   # 고정 박스는 conf 0.90이어도 normal_conf가 아님
    # (가) conf 0.10 이상 박스가 있는 후보는 모두 세 사유 중 하나 이상
    for c in collected.candidates:
        assert any(b[4] >= 0.10 for b in c.boxes)
        assert set(c.reasons) & {"fixed", "low_conf", "normal_conf"}


def test_fixed_scene_end_to_end_outputs(fixed_raw, tmp_path):
    out = tmp_path / "out"
    fp.main(["--raw", str(fixed_raw), "--model", "unused.pt", "--out", str(out), "--cams", "cam3", "--every", "1"],
            detector=fixed_detector)
    # 여러 사유로 뽑힌 이미지는 한 번만 저장: 파일 A 1장 + 파일 B 6장
    assert sorted(p.stem for p in (out / "images").glob("*.jpg")) == [
        "cam3_2026-12-28_090000"] + [f"cam3_2026-12-28_10000{k}" for k in range(6)]
    rows = read_boxes(out)
    assert len(rows) == 10
    # 고정 박스(conf 0.90)는 B의 모든 프레임에서 fixed, 다른 위치의 낮은 conf 박스는 low_conf
    assert {r["box_reason"] for r in rows if r["conf"] == "0.900" and r["image"].startswith("cam3_2026-12-28_10")} == {"fixed"}
    assert [(r["image"][-10:-4], r["conf"], r["reasons"]) for r in rows if r["box_reason"] == "low_conf"] == [
        ("100001", "0.150", "fixed;low_conf"), ("100003", "0.180", "fixed;low_conf")]
    assert [(r["image"][-10:-4], r["conf"]) for r in rows if r["box_reason"] == "normal_conf"] == [
        ("090000", "0.900"), ("100004", "0.450")]

    text = (out / "summary.txt").read_text(encoding="utf-8")
    assert section(text, "카메라·날짜·사유별 장수")[1:] == [
        "cam3 2026-12-28 fixed: 6장 / 6장", "cam3 2026-12-28 low_conf: 2장 / 2장",
        "cam3 2026-12-28 normal_conf: 2장 / 2장"]
    assert section(text, "중복 없는 저장 이미지") == ["cam3 2026-12-28: 7장", "전체: 7장 (사유별 선택 장수의 합 10장)"]


def test_fixed_scene_with_small_limit_still_picks_low_conf(fixed_raw, tmp_path):
    out = tmp_path / "out"
    fp.main(["--raw", str(fixed_raw), "--model", "unused.pt", "--out", str(out), "--cams", "cam3", "--every", "1",
             "--max-per-reason", "1"], detector=fixed_detector)
    text = (out / "summary.txt").read_text(encoding="utf-8")
    assert "cam3 2026-12-28 low_conf: 1장 / 2장" in text      # 첫 번째 사유로만 셌다면 이 줄이 없다
    assert "cam3 2026-12-28 fixed: 1장 / 6장" in text
    assert "cam3 2026-12-28 normal_conf: 1장 / 2장" in text
    assert any(r["box_reason"] == "low_conf" for r in read_boxes(out))
