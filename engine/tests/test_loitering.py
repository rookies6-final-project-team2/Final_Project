"""배회 판정 단위 테스트. 실행: engine/ 폴더에서 `python -m pytest -q`

기준: roi_cam1.json의 roi-entrance (dwell_ms 30000, clear_ms 3000, schedule null),
samples/event_loitering_start.json
"""
import copy
import json
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.rules import RuleEngine
from app.rules.loitering import LoiteringRule

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples"
ROI_CONFIG = json.loads((SAMPLES / "roi_cam1.json").read_text(encoding="utf-8"))
EVENT_LOITERING_START = json.loads((SAMPLES / "event_loitering_start.json").read_text(encoding="utf-8"))

# 엔진 발행부가 붙이는 필드와 event_id는 비교에서 뺌 (rule_module.md 2.2)
PUBLISHER_FIELDS = ("schema_version", "config_source", "config_version", "snapshot", "frame_objects")
FIRST_EVENT_ID = EVENT_LOITERING_START["event_id"]

ENTRANCE = next(roi for roi in ROI_CONFIG["rois"] if roi["roi_id"] == "roi-entrance")
LOITERING = next(rule for rule in ENTRANCE["rules"] if rule["type"] == "loitering")
DWELL_MS = LOITERING["dwell_ms"]  # 30000
CLEAR_MS = LOITERING["clear_ms"]  # 3000
TRACK_LOST_MS = ROI_CONFIG["common"]["track_lost_ms"]  # 1500
COOLDOWN_MS = ROI_CONFIG["common"]["cooldown_ms"]  # 10000

L0 = EVENT_LOITERING_START["entered_at"]  # 1795445040000 (2026-11-23 월요일 23:44:00 KST)
STEP = 100
TRACK = EVENT_LOITERING_START["track_id"]  # 9
IN_BBOX = EVENT_LOITERING_START["bbox"]  # 기준점 (0.1404, 0.9033): roi-entrance, roi-full
IN_CONF = EVENT_LOITERING_START["conf"]
OUT_BBOX = [0.8, 0.5, 0.9, 0.6]  # 기준점 (0.85, 0.6): roi-full만 (다른 규칙에 걸리지 않는 위치)


@pytest.fixture(autouse=True)
def sequential_uuid(monkeypatch):
    """uuid.uuid4()가 첫 값은 샘플 event_id, 이후는 1씩 늘어나는 값을 돌려주게 한다."""
    base = int(FIRST_EVENT_ID.replace("-", ""), 16)
    counter = iter(range(10 ** 6))
    monkeypatch.setattr(uuid, "uuid4", lambda: uuid.UUID(int=base + next(counter)))


def make_engine(config=None):
    """roi_cam1.json 기준 RuleEngine을 만든다."""
    return RuleEngine("cam1", copy.deepcopy(config or ROI_CONFIG))


def obj(bbox=IN_BBOX, track_id=TRACK, conf=IN_CONF):
    """탐지 객체 1개."""
    return {"track_id": track_id, "class": "person", "conf": conf, "bbox": list(bbox)}


INSIDE = [obj()]
OUTSIDE = [obj(OUT_BBOX)]


def span(start, end, objects, step=STEP):
    """start~end(포함)를 step 간격으로 나눈 (ts, objects) 목록."""
    return [(ts, objects) for ts in range(start, end + 1, step)]


def play(engine, *spans):
    """구간들을 이어서 처리하고 (ts, 결과) 목록을 돌려준다."""
    frames = [item for one in spans for item in one]
    return [
        (ts, engine.process({
            "frame_seq": seq, "ts": ts, "ts_source": "ntp",
            "width": 1280, "height": 720, "objects": objects,
        }))
        for seq, (ts, objects) in enumerate(frames)
    ]


def loitering_events(results):
    """결과 목록에서 배회 이벤트만 모은다."""
    return [e for _ts, out in results for e in out["events"] if e["type"] == "loitering"]


def comparable(message):
    """엔진 발행부 필드와 event_id를 뺀 사본."""
    return {k: v for k, v in message.items() if k not in PUBLISHER_FIELDS and k != "event_id"}


def loitering_rule(engine):
    """엔진 안의 roi-entrance 배회 규칙."""
    return next(rule for rule in engine._rules if isinstance(rule, LoiteringRule))


def candidates(engine):
    """배회 규칙이 보관 중인 후보 수."""
    return loitering_rule(engine).state_counts()["candidates"]


def kst_ms(year, month, day, hour, minute, second=0):
    """KST 시각을 epoch ms로 바꾼다."""
    return int(datetime(year, month, day, hour, minute, second, tzinfo=ZoneInfo("Asia/Seoul")).timestamp()) * 1000


def with_loitering_schedule(schedule, **changes):
    """roi-entrance 배회 규칙의 schedule(과 다른 키)만 바꾼 설정."""
    config = copy.deepcopy(ROI_CONFIG)
    roi = next(r for r in config["rois"] if r["roi_id"] == "roi-entrance")
    rule = next(r for r in roi["rules"] if r["type"] == "loitering")
    rule["schedule"] = schedule
    rule.update(changes)
    return config


NIGHT = {"tz": "Asia/Seoul", "windows": [{"days": [1, 2, 3, 4, 5, 6, 7], "start": "22:00", "end": "07:00"}]}


# ---------- start ----------

def test_start_after_dwell_matches_sample():
    engine = make_engine()
    results = play(engine, span(L0, L0 + DWELL_MS, INSIDE))
    events = loitering_events(results)
    assert len(events) == 1
    start = events[0]
    assert comparable(start) == comparable(EVENT_LOITERING_START)
    assert start["event_id"] == FIRST_EVENT_ID
    assert (start["entered_at"], start["started_at"], start["duration_ms"]) == (
        1795445040000, 1795445070000, 30000)
    # 마지막 프레임 objects의 roi_ids는 샘플 frame_objects와 같음
    assert results[-1][1]["objects"][0]["roi_ids"] == EVENT_LOITERING_START["frame_objects"][0]["roi_ids"]


def test_no_start_at_29900ms():
    engine = make_engine()
    results = play(engine, span(L0, L0 + DWELL_MS - 100, INSIDE))
    assert loitering_events(results) == []
    assert candidates(engine) == 1


def test_rule_field_matches_sample():
    engine = make_engine()
    start = loitering_events(play(engine, span(L0, L0 + DWELL_MS, INSIDE)))[0]
    assert start["rule"] == EVENT_LOITERING_START["rule"]
    assert list(start["rule"]) == ["type", "dwell_ms", "clear_ms", "schedule", "min_conf", "track_lost_ms", "cooldown_ms"]


# ---------- start 전 밖으로 나감 ----------

def test_outside_2900ms_then_back_keeps_counting():
    # L0+10000 에 나감 → L0+12900 까지 밖(2900ms) → 돌아옴. 밖에 있던 시간도 체류 시간에 포함
    engine = make_engine()
    results = play(
        engine,
        span(L0, L0 + 9900, INSIDE),
        span(L0 + 10000, L0 + 12900, OUTSIDE),
        span(L0 + 13000, L0 + DWELL_MS, INSIDE),
    )
    events = loitering_events(results)
    assert len(events) == 1
    assert events[0]["entered_at"] == L0
    assert events[0]["started_at"] == L0 + DWELL_MS
    assert events[0]["duration_ms"] == DWELL_MS


def test_outside_exactly_3000ms_discards_candidate():
    # L0+10000 에 나감 → L0+13000 프레임에서 밖에 정확히 3000ms → 후보 폐기
    engine = make_engine()
    results = play(engine, span(L0, L0 + 9900, INSIDE), span(L0 + 10000, L0 + 12900, OUTSIDE))
    assert candidates(engine) == 1
    results += play(engine, span(L0 + 13000, L0 + 13000, OUTSIDE))
    assert candidates(engine) == 0

    back = L0 + 13100
    results += play(engine, span(back, back + DWELL_MS, INSIDE))
    events = loitering_events(results)
    assert len(events) == 1
    assert events[0]["entered_at"] == back  # 체류 시간 초기화 후 다시 셈
    assert events[0]["started_at"] == back + DWELL_MS


def test_first_seen_outside_does_not_create_candidate():
    engine = make_engine()
    play(engine, span(L0, L0 + 5000, OUTSIDE))
    assert candidates(engine) == 0


# ---------- start 전 안 보임 ----------

def test_unseen_after_leaving_is_discarded_after_clear_ms():
    # 밖에서 마지막으로 본 L0+12000 → 안 보임. 나간 지(L0+10000) 3000ms가 되는 L0+13000 에 폐기.
    # 이때 안 보인 시간은 1000ms(< track_lost_ms 1500)라 _expire_unseen 훅이 버린 것
    engine = make_engine()
    play(
        engine,
        span(L0, L0 + 9900, INSIDE),
        span(L0 + 10000, L0 + 12000, OUTSIDE),
        span(L0 + 12100, L0 + 12900, []),
    )
    assert candidates(engine) == 1
    play(engine, span(L0 + 13000, L0 + 13000, []))
    assert candidates(engine) == 0

    back = L0 + 13100  # 마지막 관측 뒤 1100ms: track_lost_ms만 봤다면 후보가 남아 entered_at L0 이었을 것
    events = loitering_events(play(engine, span(back, back + DWELL_MS, INSIDE)))
    assert events[0]["entered_at"] == back


def test_unseen_inside_is_kept_within_track_lost_ms():
    # ROI 안에서 L0+5000 에 마지막으로 보고 L0+6500 에 복귀 (안 보인 시간 1500ms = track_lost_ms 이내)
    engine = make_engine()
    results = play(
        engine,
        span(L0, L0 + 5000, INSIDE),
        span(L0 + 5100, L0 + 6400, []),
        span(L0 + 6500, L0 + DWELL_MS, INSIDE),
    )
    events = loitering_events(results)
    assert len(events) == 1
    assert events[0]["entered_at"] == L0


def test_unseen_inside_is_discarded_after_track_lost_ms():
    # ROI 안에서 L0+5000 에 마지막으로 보고 L0+6600 에 복귀 (1600ms > track_lost_ms) → 새 entered_at
    engine = make_engine()
    back = L0 + 6600
    results = play(
        engine,
        span(L0, L0 + 5000, INSIDE),
        span(L0 + 5100, L0 + 6500, []),
        span(back, back + DWELL_MS, INSIDE),
    )
    events = loitering_events(results)
    assert len(events) == 1
    assert events[0]["entered_at"] == back


def test_unseen_inside_is_not_discarded_by_clear_ms():
    # track_lost_ms를 clear_ms보다 길게 하면, ROI 안에서 안 보인 후보는 clear_ms가 지나도 남아야 함
    config = copy.deepcopy(ROI_CONFIG)
    config["common"]["track_lost_ms"] = 5000
    engine = make_engine(config)
    results = play(
        engine,
        span(L0, L0 + 5000, INSIDE),
        span(L0 + 5100, L0 + 9000, []),   # 4000ms 안 보임 (clear_ms 3000 초과, track_lost_ms 5000 이내)
        span(L0 + 9100, L0 + DWELL_MS, INSIDE),
    )
    events = loitering_events(results)
    assert len(events) == 1
    assert events[0]["entered_at"] == L0


# ---------- 시간대 ----------

def test_outside_schedule_does_not_start_but_fills_roi_ids():
    ts0 = kst_ms(2026, 11, 23, 14, 0)
    engine = make_engine(with_loitering_schedule(NIGHT))
    results = play(engine, span(ts0, ts0 + DWELL_MS + 10000, INSIDE))
    assert loitering_events(results) == []
    assert all(out["objects"][0]["roi_ids"] == ["roi-entrance", "roi-full"] for _ts, out in results)


def test_stayed_before_schedule_counts_from_schedule_start():
    enter = kst_ms(2026, 11, 23, 21, 59, 50)
    window_start = kst_ms(2026, 11, 23, 22, 0)
    engine = make_engine(with_loitering_schedule(NIGHT))
    events = loitering_events(play(engine, span(enter, window_start + DWELL_MS + 1000, INSIDE)))
    assert len(events) == 1
    assert events[0]["entered_at"] == window_start
    assert events[0]["started_at"] == window_start + DWELL_MS
    assert events[0]["duration_ms"] == DWELL_MS


# ---------- start 이후 (BaseRule 공통 흐름) ----------

START_TS = L0 + DWELL_MS


def test_update_every_5000ms_after_start():
    engine = make_engine()
    events = loitering_events(play(engine, span(L0, START_TS + 10000, INSIDE)))
    assert [(e["state"], e["seq"], e["ts"], e["duration_ms"]) for e in events] == [
        ("start", 0, START_TS, 30000),
        ("update", 1, START_TS + 5000, 35000),
        ("update", 2, START_TS + 10000, 40000),
    ]
    assert len({e["event_id"] for e in events}) == 1


def test_condition_cleared_after_clear_ms_outside():
    out_at = START_TS + 1000
    engine = make_engine()
    events = loitering_events(play(
        engine, span(L0, out_at - 100, INSIDE), span(out_at, out_at + CLEAR_MS, OUTSIDE),
    ))
    assert [(e["state"], e["seq"]) for e in events] == [("start", 0), ("end", 1)]
    end = events[1]
    assert end["end_reason"] == "condition_cleared"
    assert end["ended_at"] == out_at
    assert end["ts"] == out_at + CLEAR_MS
    assert end["duration_ms"] == out_at - L0
    assert end["bbox"] == OUT_BBOX


def test_return_within_clear_ms_after_start_keeps_event():
    out_at = START_TS + 1000
    engine = make_engine()
    events = loitering_events(play(
        engine,
        span(L0, out_at - 100, INSIDE),
        span(out_at, out_at + CLEAR_MS - 100, OUTSIDE),
        span(out_at + CLEAR_MS, START_TS + 5000, INSIDE),
    ))
    assert [(e["state"], e["seq"]) for e in events] == [("start", 0), ("update", 1)]


def test_track_lost_after_start():
    last_seen = START_TS + 1000
    engine = make_engine()
    events = loitering_events(play(
        engine, span(L0, last_seen, INSIDE), span(last_seen + 100, last_seen + TRACK_LOST_MS, []),
    ))
    end = events[-1]
    assert (end["state"], end["end_reason"]) == ("end", "track_lost")
    assert end["ended_at"] == last_seen
    assert end["ts"] == last_seen + TRACK_LOST_MS
    assert end["duration_ms"] == last_seen - L0


def test_schedule_ended_after_start():
    enter = kst_ms(2026, 11, 24, 6, 59, 0)
    seven = kst_ms(2026, 11, 24, 7, 0)
    engine = make_engine(with_loitering_schedule(NIGHT))
    events = loitering_events(play(engine, span(enter, seven + 1000, INSIDE)))
    # start 06:59:30 → update 06:59:35 · 40 · 45 · 50 · 55 (seq 1~5) → 07:00:00 schedule_ended (seq 6)
    assert [(e["state"], e["seq"], e["ts"]) for e in events] == (
        [("start", 0, enter + DWELL_MS)]
        + [("update", n, enter + DWELL_MS + 5000 * n) for n in range(1, 6)]
        + [("end", 6, seven)]
    )
    end = events[-1]
    assert end["end_reason"] == "schedule_ended"
    assert end["ended_at"] == seven and end["ts"] == seven
    assert end["duration_ms"] == seven - enter


def test_cooldown_blocks_new_candidate_then_restarts():
    out_at = START_TS + 1000
    end_ts = out_at + CLEAR_MS
    cooldown_end = end_ts + COOLDOWN_MS
    engine = make_engine()
    results = play(
        engine,
        span(L0, out_at - 100, INSIDE),
        span(out_at, end_ts, OUTSIDE),
        span(end_ts + 100, cooldown_end + DWELL_MS, INSIDE),  # 쿨다운 중에도 계속 ROI 안
    )
    events = loitering_events(results)
    assert [(e["state"], e["seq"]) for e in events] == [("start", 0), ("end", 1), ("start", 0)]
    first, _end, second = events
    assert second["event_id"] != first["event_id"]
    assert second["entered_at"] == cooldown_end  # 쿨다운이 끝난 첫 프레임부터 다시 셈
    assert second["started_at"] == cooldown_end + DWELL_MS


def test_other_track_is_independent_of_cooldown():
    out_at = START_TS + 1000
    end_ts = out_at + CLEAR_MS
    other_bbox = [0.15, 0.4, 0.2, 0.9]  # 기준점 (0.175, 0.9): roi-entrance
    engine = make_engine()
    results = play(
        engine,
        span(L0, out_at - 100, INSIDE),
        span(out_at, end_ts, OUTSIDE),
        span(end_ts + 100, end_ts + 100 + DWELL_MS, [obj(), obj(other_bbox, track_id=10)]),
    )
    after_end = loitering_events(results)[2:]
    assert [(e["state"], e["track_id"]) for e in after_end] == [("start", 10)]
    assert after_end[0]["entered_at"] == end_ts + 100


def test_loitering_state_does_not_grow():
    engine = make_engine()
    ts = L0
    for visit in range(20):
        track_id = 100 + visit
        play(engine, span(ts, ts + 2000, [obj(track_id=track_id)]))
        play(engine, span(ts + 2100, ts + 2500, [obj(OUT_BBOX, track_id=track_id)]))
        ts += 2600
    play(engine, [(ts + CLEAR_MS + TRACK_LOST_MS, [])])
    assert loitering_rule(engine).state_counts() == {"candidates": 0, "active": 0, "cooldowns": 0}
