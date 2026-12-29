"""침입 판정 start 단위 테스트. 실행: engine/ 폴더에서 `python -m pytest -q`"""
import copy
import json
import logging
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.rules import RuleEngine
from app.rules.schedule import Schedule

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples"
ROI_CONFIG = json.loads((SAMPLES / "roi_cam1.json").read_text(encoding="utf-8"))
EVENT_START = json.loads((SAMPLES / "event_start.json").read_text(encoding="utf-8"))
MIN_CONF = ROI_CONFIG["common"]["min_conf"]
LOW_CONF = round(MIN_CONF - 0.01, 2)  # min_conf 미만

# 엔진 발행부가 붙이는 필드와 테스트에서 고정하는 event_id는 비교에서 뺌 (rule_module.md 2.2)
PUBLISHER_FIELDS = ("schema_version", "config_source", "config_version", "snapshot", "frame_objects")
FIXED_EVENT_ID = "3f1c2a9e-6b1d-4c3e-9a51-2d7c0f8e4b11"

T0 = 1795445016123  # event_start.json 의 entered_at (2026-11-23 월요일 23:43:36 KST, 침입 시간대 안)
STEP = 100
INSIDE_BBOX = [0.4123, 0.3011, 0.4987, 0.882]  # 기준점 (0.4555, 0.882): roi-store, roi-full
OUTSIDE_BBOX = [0.1502, 0.3204, 0.2311, 0.8805]  # 기준점 (0.19065, 0.8805): roi-entrance, roi-full
EXPECTED_ROI_IDS = ["roi-store", "roi-full"]


@pytest.fixture(autouse=True)
def fixed_uuid(monkeypatch):
    """uuid.uuid4()를 고정값으로 바꿔 event_id를 비교할 수 있게 한다."""
    monkeypatch.setattr(uuid, "uuid4", lambda: uuid.UUID(FIXED_EVENT_ID))


def make_engine(config=None):
    """roi_cam1.json 기준 RuleEngine을 만든다."""
    return RuleEngine("cam1", copy.deepcopy(config or ROI_CONFIG))


def obj(bbox=INSIDE_BBOX, track_id=7, conf=0.912):
    """탐지 객체 1개."""
    return {"track_id": track_id, "class": "person", "conf": conf, "bbox": list(bbox)}


def frame(ts, objects, seq=0):
    """FrameInput 1개."""
    return {
        "frame_seq": seq, "ts": ts, "ts_source": "ntp",
        "width": 1280, "height": 720, "objects": objects,
    }


def run(engine, start, end, objects_fn, step=STEP):
    """start~end(포함)를 step 간격으로 처리하고 (ts, 결과) 목록을 돌려준다."""
    results = []
    for i, ts in enumerate(range(start, end + 1, step)):
        results.append((ts, engine.process(frame(ts, objects_fn(ts), i))))
    return results


def all_events(results):
    """결과 목록에서 이벤트만 모은다."""
    return [event for _ts, out in results for event in out["events"]]


def without_publisher_fields(message):
    """엔진 발행부 필드와 event_id를 뺀 사본."""
    return {k: v for k, v in message.items() if k not in PUBLISHER_FIELDS and k != "event_id"}


def kst_ms(year, month, day, hour, minute, second=0, ms=0):
    """KST 시각을 epoch ms로 바꾼다."""
    dt = datetime(year, month, day, hour, minute, second, tzinfo=ZoneInfo("Asia/Seoul"))
    return int(dt.timestamp()) * 1000 + ms


# ---------- I-1 ----------

def test_i1_start_matches_sample():
    engine = make_engine()
    results = run(engine, T0, T0 + 1000, lambda ts: [obj()])

    # 1000ms가 채워지는 마지막 프레임에서만 이벤트가 나옴
    assert all(out["events"] == [] for _ts, out in results[:-1])
    events = results[-1][1]["events"]
    assert len(events) == 1
    event = events[0]
    assert without_publisher_fields(event) == without_publisher_fields(EVENT_START)
    assert event["event_id"] == FIXED_EVENT_ID
    # 확인용으로 핵심 값은 따로도 비교
    assert (event["seq"], event["state"], event["ended_at"], event["end_reason"]) == (0, "start", None, None)
    assert (event["entered_at"], event["started_at"], event["ts"], event["duration_ms"]) == (
        1795445016123, 1795445017123, 1795445017123, 1000)


def test_i1_event_key_order_and_objects_roi_ids():
    engine = make_engine()
    results = run(engine, T0, T0 + 1000, lambda ts: [obj()])
    expected_keys = [k for k in EVENT_START if k not in PUBLISHER_FIELDS]
    assert list(results[-1][1]["events"][0].keys()) == expected_keys
    assert all(out["objects"][0]["roi_ids"] == EXPECTED_ROI_IDS for _ts, out in results)


def test_start_is_emitted_only_once_while_active():
    engine = make_engine()
    results = run(engine, T0, T0 + 3000, lambda ts: [obj()])
    assert len(all_events(results)) == 1


def test_input_frame_is_not_modified():
    engine = make_engine()
    f = frame(T0, [obj()])
    before = copy.deepcopy(f)
    engine.process(f)
    assert f == before


# ---------- I-2 ----------

def test_i2_leaving_before_min_ms_makes_no_event():
    engine = make_engine()
    results = run(engine, T0, T0 + 500, lambda ts: [obj()])
    results += run(engine, T0 + 600, T0 + 3000, lambda ts: [obj(OUTSIDE_BBOX)])
    assert all_events(results) == []


def test_leaving_resets_candidate_entered_at():
    # 나갔다가(후보 폐기) 다시 들어오면 새 entered_at부터 min_ms를 셈
    engine = make_engine()
    run(engine, T0, T0 + 500, lambda ts: [obj()])
    run(engine, T0 + 600, T0 + 700, lambda ts: [obj(OUTSIDE_BBOX)])
    results = run(engine, T0 + 800, T0 + 1800, lambda ts: [obj()])
    events = all_events(results)
    assert len(events) == 1
    assert events[0]["entered_at"] == T0 + 800
    assert events[0]["started_at"] == T0 + 1800


# ---------- I-7 ----------

def test_i7_outside_schedule_makes_no_event_but_fills_roi_ids():
    ts0 = kst_ms(2026, 11, 23, 14, 0)  # 같은 날 14:00 KST, 22:00~07:00 시간대 밖
    assert ts0 == 1795410000000
    engine = make_engine()
    results = run(engine, ts0, ts0 + 3000, lambda ts: [obj()])
    assert all_events(results) == []
    assert all(out["objects"][0]["roi_ids"] == EXPECTED_ROI_IDS for _ts, out in results)


def test_entered_before_schedule_counts_min_ms_from_schedule_start():
    # 21:59:59.000 진입 → 22:00:00.000 에는 start 없음, 22:00:01.000 에 start
    ts0 = kst_ms(2026, 11, 23, 21, 59, 59)
    schedule_start = kst_ms(2026, 11, 23, 22, 0)
    engine = make_engine()
    results = run(engine, ts0, schedule_start + 1500, lambda ts: [obj()])

    assert all(out["events"] == [] for ts, out in results if ts <= schedule_start)  # 22:00:00.000 포함
    events = all_events(results)
    assert len(events) == 1
    assert events[0]["entered_at"] == schedule_start  # 실제 진입(21:59:59)이 아니라 구간 시작
    assert events[0]["started_at"] == schedule_start + 1000
    assert events[0]["ts"] == schedule_start + 1000
    assert events[0]["duration_ms"] == 1000


def test_entered_at_uses_schedule_start_even_if_first_frame_in_window_is_later():
    # 구간 시작 직후(22:00:00.050)에 처음 시간대 안 프레임이 와도 entered_at은 22:00:00.000
    schedule_start = kst_ms(2026, 11, 23, 22, 0)
    engine = make_engine()
    engine.process(frame(schedule_start - 950, [obj()]))   # 21:59:59.050 진입
    engine.process(frame(schedule_start + 50, [obj()]))    # 22:00:00.050 (끊김 1000ms, track_lost_ms 이내)
    out = engine.process(frame(schedule_start + 1000, [obj()]))
    assert out["events"][0]["entered_at"] == schedule_start
    assert out["events"][0]["duration_ms"] == 1000


def test_stayed_since_evening_starts_one_second_after_schedule_start():
    # 18:00 진입 후 계속 체류 → 22:00:01 start, entered_at 22:00:00 (감시 밖 체류는 제외)
    ts0 = kst_ms(2026, 11, 23, 18, 0)
    schedule_start = kst_ms(2026, 11, 23, 22, 0)
    engine = make_engine()
    results = run(engine, ts0, schedule_start + 2000, lambda ts: [obj()], step=1000)
    events = all_events(results)
    assert len(events) == 1
    assert events[0]["entered_at"] == schedule_start
    assert events[0]["started_at"] == schedule_start + 1000
    assert events[0]["duration_ms"] == 1000


def test_leaving_schedule_discards_candidate_and_next_schedule_counts_again():
    # 06:59:59 진입 → 07:00 시간대 끝(후보 폐기, start 없음) → 계속 체류 → 다음 22:00 부터 다시 셈
    config = copy.deepcopy(ROI_CONFIG)
    config["common"]["track_lost_ms"] = 10 ** 9  # 이 테스트는 듬성듬성한 프레임으로 장시간 체류를 흉내 냄
    engine = make_engine(config)
    enter = kst_ms(2026, 11, 24, 6, 59, 59)
    next_start = kst_ms(2026, 11, 24, 22, 0)
    timeline = [
        enter,
        enter + 500,                             # 06:59:59.500 (세는 중, 500ms)
        kst_ms(2026, 11, 24, 7, 0),              # 07:00:00.000 시간대 끝: 폐기
        kst_ms(2026, 11, 24, 12, 0),
        kst_ms(2026, 11, 24, 21, 59, 59),
        next_start,
        next_start + 500,
        next_start + 1000,
    ]
    results = [engine.process(frame(ts, [obj()], i)) for i, ts in enumerate(timeline)]
    events = [e for out in results for e in out["events"]]
    assert all(out["events"] == [] for out in results[:-1])  # 07:00 이전 구간에서는 start 없음
    assert len(events) == 1
    assert events[0]["entered_at"] == next_start
    assert events[0]["started_at"] == next_start + 1000
    assert events[0]["duration_ms"] == 1000


def test_schedule_null_always_judges_and_entered_at_is_actual_entry():
    config = copy.deepcopy(ROI_CONFIG)
    config["rois"][0]["rules"][0]["schedule"] = None
    ts0 = kst_ms(2026, 11, 23, 14, 0)
    engine = make_engine(config)
    events = all_events(run(engine, ts0, ts0 + 1000, lambda ts: [obj()]))
    assert len(events) == 1
    assert events[0]["entered_at"] == ts0  # schedule null이면 실제 진입 시각
    assert events[0]["started_at"] == ts0 + 1000
    assert events[0]["rule"]["schedule"] is None


def _config_with_days(days):
    """roi-store 침입 규칙의 schedule.days만 바꾼 설정."""
    config = copy.deepcopy(ROI_CONFIG)
    config["rois"][0]["rules"][0]["schedule"]["windows"][0]["days"] = days
    return config


def test_tuesday_0200_is_not_monitored_when_days_is_tuesday_only():
    # 화요일 02:00 은 월요일 22:00 에 시작한 구간 → days=[2]에는 없으므로 감시 안 함
    ts0 = kst_ms(2026, 11, 24, 2, 0)
    engine = make_engine(_config_with_days([2]))
    results = run(engine, ts0, ts0 + 3000, lambda ts: [obj()])
    assert all_events(results) == []
    assert results[0][1]["objects"][0]["roi_ids"] == EXPECTED_ROI_IDS


def test_tuesday_0200_is_monitored_when_days_is_monday_only():
    # days=[1](월)이면 월요일 22:00 구간의 화요일 02:00 은 감시함. entered_at은 실제 진입(02:00)
    ts0 = kst_ms(2026, 11, 24, 2, 0)
    engine = make_engine(_config_with_days([1]))
    events = all_events(run(engine, ts0, ts0 + 1000, lambda ts: [obj()]))
    assert len(events) == 1
    assert events[0]["entered_at"] == ts0
    assert events[0]["started_at"] == ts0 + 1000


def test_schedule_window_start_values():
    schedule = Schedule(ROI_CONFIG["rois"][0]["rules"][0]["schedule"])  # 매일 22:00~07:00
    mon_2200 = kst_ms(2026, 11, 23, 22, 0)
    assert schedule.window_start(kst_ms(2026, 11, 23, 23, 0)) == mon_2200
    assert schedule.window_start(kst_ms(2026, 11, 24, 2, 0)) == mon_2200     # 자정 넘어도 시작한 날의 22:00
    assert schedule.window_start(kst_ms(2026, 11, 24, 6, 59, 59, 999)) == mon_2200
    assert schedule.window_start(kst_ms(2026, 11, 24, 7, 0)) is None         # 시간대 밖
    assert schedule.window_start(kst_ms(2026, 11, 23, 14, 0)) is None
    assert Schedule(None).window_start(kst_ms(2026, 11, 23, 14, 0)) is None  # schedule null → 시작 시각 없음
    assert Schedule(None).contains(kst_ms(2026, 11, 23, 14, 0)) is True


def test_schedule_contains_boundaries_and_midnight():
    schedule = Schedule(ROI_CONFIG["rois"][0]["rules"][0]["schedule"])  # 매일 22:00~07:00
    assert schedule.contains(kst_ms(2026, 11, 23, 22, 0)) is True
    assert schedule.contains(kst_ms(2026, 11, 23, 21, 59, 59, 999)) is False
    assert schedule.contains(kst_ms(2026, 11, 24, 6, 59, 59, 999)) is True
    assert schedule.contains(kst_ms(2026, 11, 24, 7, 0)) is False
    assert schedule.contains(kst_ms(2026, 11, 24, 2, 0)) is True


def test_schedule_days_follow_start_day_for_midnight_window():
    # 월요일(1)만 지정한 22:00~07:00. 구간이 속한 요일은 시작한 날 기준 (윤수연 확인 12/8)
    monday_only = Schedule({"tz": "Asia/Seoul", "windows": [{"days": [1], "start": "22:00", "end": "07:00"}]})
    assert monday_only.contains(kst_ms(2026, 11, 23, 23, 0)) is True    # 월요일 23:00
    assert monday_only.contains(kst_ms(2026, 11, 24, 2, 0)) is True     # 화요일 02:00 (월요일 구간)
    assert monday_only.contains(kst_ms(2026, 11, 23, 2, 0)) is False    # 월요일 02:00 (일요일 구간)
    assert monday_only.contains(kst_ms(2026, 11, 24, 23, 0)) is False   # 화요일 23:00


# ---------- I-9 ----------

def test_i9_low_conf_makes_no_event_but_fills_roi_ids():
    engine = make_engine()
    results = run(engine, T0, T0 + 3000, lambda ts: [obj(conf=LOW_CONF)])
    assert all_events(results) == []
    assert all(out["objects"][0]["roi_ids"] == EXPECTED_ROI_IDS for _ts, out in results)


def test_conf_equal_to_min_conf_is_judged():
    engine = make_engine()
    events = all_events(run(engine, T0, T0 + 1000, lambda ts: [obj(conf=MIN_CONF)]))
    assert len(events) == 1


# ---------- I-10 ----------

def test_i10_null_track_id_makes_no_event_but_fills_roi_ids():
    engine = make_engine()
    results = run(engine, T0, T0 + 3000, lambda ts: [obj(track_id=None)])
    assert all_events(results) == []
    assert all(out["objects"][0]["roi_ids"] == EXPECTED_ROI_IDS for _ts, out in results)


# ---------- 시작 전 트랙 소실 ----------

@pytest.mark.parametrize("send_empty_frames", [True, False])
def test_short_gap_keeps_entered_at(send_empty_frames):
    # 마지막으로 본 T0+300 → 복귀 T0+800 : 0.5초 끊김 (track_lost_ms 1500 이내)
    engine = make_engine()
    results = run(engine, T0, T0 + 300, lambda ts: [obj()])
    if send_empty_frames:
        results += run(engine, T0 + 400, T0 + 700, lambda ts: [])
    results += run(engine, T0 + 800, T0 + 1200, lambda ts: [obj()])
    events = all_events(results)
    assert len(events) == 1
    assert events[0]["entered_at"] == T0
    assert events[0]["started_at"] == T0 + 1000  # 끊긴 시간도 체류 시간에 포함해 이어서 셈
    assert events[0]["duration_ms"] == 1000


@pytest.mark.parametrize("send_empty_frames", [True, False])
def test_long_gap_discards_candidate_and_restarts_entered_at(send_empty_frames):
    # 마지막으로 본 T0+300 → 복귀 T0+2300 : 2초 끊김 (track_lost_ms 1500 초과)
    engine = make_engine()
    results = run(engine, T0, T0 + 300, lambda ts: [obj()])
    if send_empty_frames:
        results += run(engine, T0 + 400, T0 + 2200, lambda ts: [])
    results += run(engine, T0 + 2300, T0 + 3500, lambda ts: [obj()])
    events = all_events(results)
    assert len(events) == 1
    assert events[0]["entered_at"] == T0 + 2300
    assert events[0]["started_at"] == T0 + 3300
    assert events[0]["duration_ms"] == 1000


def test_gap_exactly_track_lost_ms_keeps_candidate():
    # 안 보인 시간이 정확히 track_lost_ms(1500)이면 "이내"로 보고 유지
    engine = make_engine()
    run(engine, T0, T0 + 300, lambda ts: [obj()])
    results = run(engine, T0 + 1800, T0 + 1800, lambda ts: [obj()])
    events = all_events(results)
    assert len(events) == 1
    assert events[0]["entered_at"] == T0


# ---------- ts 역행 ----------

def test_ts_going_back_does_not_affect_judgement(caplog):
    engine = make_engine()
    results = run(engine, T0, T0 + 600, lambda ts: [obj()])
    with caplog.at_level(logging.WARNING):
        # 역행·동일 ts 프레임: 후보를 폐기시킬 객체(ROI 밖)를 실어도 영향이 없어야 함
        back = engine.process(frame(T0 + 300, [obj(OUTSIDE_BBOX)]))
        same = engine.process(frame(T0 + 600, [obj(OUTSIDE_BBOX)]))
    assert back["events"] == [] and same["events"] == []
    assert back["objects"][0]["roi_ids"] == ["roi-entrance", "roi-full"]  # roi_ids는 채움
    assert len([r for r in caplog.records if r.levelno == logging.WARNING]) == 2

    results += run(engine, T0 + 700, T0 + 1200, lambda ts: [obj()])
    events = all_events(results)
    assert len(events) == 1
    assert events[0]["entered_at"] == T0
    assert events[0]["started_at"] == T0 + 1000


# ---------- 기타 ----------

def test_disabled_roi_is_not_judged_but_roi_ids_are_filled():
    config = copy.deepcopy(ROI_CONFIG)
    config["rois"][0]["enabled"] = False
    engine = make_engine(config)
    results = run(engine, T0, T0 + 3000, lambda ts: [obj()])
    assert all_events(results) == []
    assert results[0][1]["objects"][0]["roi_ids"] == EXPECTED_ROI_IDS


def test_two_tracks_start_independently_in_track_order():
    engine = make_engine()
    other = [0.5, 0.3011, 0.58, 0.8]
    results = run(engine, T0, T0 + 1000, lambda ts: [obj(), obj(other, track_id=8)])
    events = all_events(results)
    assert [e["track_id"] for e in events] == [7, 8]


def test_update_config_restarts_intrusion_candidate_with_new_min_ms():
    engine = make_engine()
    assert all_events(run(engine, T0, T0 + 800, lambda ts: [obj()])) == []
    config = copy.deepcopy(ROI_CONFIG)
    config["rois"] = config["rois"][:1]
    config["rois"][0]["rules"][0]["min_ms"] = 500
    assert engine.update_config(config, T0 + 800) == []

    # 같은 시각의 중복 프레임은 교체 후에도 후보 시간을 시작하지 않는다.
    (start,) = all_events(run(engine, T0 + 800, T0 + 1400, lambda ts: [obj()]))
    assert start["state"] == "start"
    assert start["entered_at"] == T0 + 900
    assert start["started_at"] == T0 + 1400
