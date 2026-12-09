"""침입 판정 update · end · 쿨다운 단위 테스트. 실행: engine/ 폴더에서 `python -m pytest -q`"""
import copy
import json
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.rules import RuleEngine
from app.rules.intrusion import Schedule

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples"
ROI_CONFIG = json.loads((SAMPLES / "roi_cam1.json").read_text(encoding="utf-8"))
EVENT_UPDATE = json.loads((SAMPLES / "event_update.json").read_text(encoding="utf-8"))
EVENT_END = json.loads((SAMPLES / "event_end.json").read_text(encoding="utf-8"))
MIN_CONF = ROI_CONFIG["common"]["min_conf"]
LOW_CONF = round(MIN_CONF - 0.01, 2)  # min_conf 미만

# 엔진 발행부가 붙이는 필드와 event_id는 비교에서 뺌 (rule_module.md 2.2)
PUBLISHER_FIELDS = ("schema_version", "config_source", "config_version", "snapshot", "frame_objects")
FIRST_EVENT_ID = "3f1c2a9e-6b1d-4c3e-9a51-2d7c0f8e4b11"

T0 = 1795445016123  # event_start.json 의 entered_at (2026-11-23 월요일 23:43:36 KST, 침입 시간대 안)
STEP = 100
INSIDE_BBOX = [0.4123, 0.3011, 0.4987, 0.882]  # 기준점 (0.4555, 0.882): roi-store, roi-full
OTHER_INSIDE_BBOX = [0.5, 0.3011, 0.58, 0.8]  # 기준점 (0.54, 0.8): roi-store, roi-full
OUTSIDE_BBOX = [0.1502, 0.3204, 0.2311, 0.8805]  # event_end.json 의 bbox, roi-store 밖
UPDATE_BBOX = EVENT_UPDATE["bbox"]  # event_update.json 의 bbox, roi-store 안


@pytest.fixture(autouse=True)
def sequential_uuid(monkeypatch):
    """uuid.uuid4()가 첫 값은 샘플 event_id, 이후는 1씩 늘어나는 값을 돌려주게 한다 (이벤트마다 다른 id)."""
    base = int(FIRST_EVENT_ID.replace("-", ""), 16)
    counter = iter(range(10 ** 6))
    monkeypatch.setattr(uuid, "uuid4", lambda: uuid.UUID(int=base + next(counter)))


def make_engine(config=None):
    """roi_cam1.json 기준 RuleEngine을 만든다."""
    return RuleEngine("cam1", copy.deepcopy(config or ROI_CONFIG))


def obj(bbox=INSIDE_BBOX, track_id=7, conf=0.912):
    """탐지 객체 1개."""
    return {"track_id": track_id, "class": "person", "conf": conf, "bbox": list(bbox)}


def span(start, end, objects, step=STEP):
    """start~end(포함)를 step 간격으로 나눈 (ts, objects) 목록. objects는 목록 또는 ts를 받는 함수."""
    return [(ts, objects(ts) if callable(objects) else objects) for ts in range(start, end + 1, step)]


def play(engine, *spans):
    """구간들을 이어서 처리하고 (ts, 결과) 목록을 돌려준다."""
    results = []
    frames = [item for one in spans for item in one]
    for seq, (ts, objects) in enumerate(frames):
        results.append((ts, engine.process({
            "frame_seq": seq, "ts": ts, "ts_source": "ntp",
            "width": 1280, "height": 720, "objects": objects,
        })))
    return results


def events_of(results):
    """결과 목록에서 이벤트만 모은다."""
    return [event for _ts, out in results for event in out["events"]]


def of_state(events, state):
    """state가 같은 이벤트만 고른다."""
    return [event for event in events if event["state"] == state]


def comparable(message):
    """엔진 발행부 필드와 event_id를 뺀 사본."""
    return {k: v for k, v in message.items() if k not in PUBLISHER_FIELDS and k != "event_id"}


def kst_ms(year, month, day, hour, minute, second=0, ms=0):
    """KST 시각을 epoch ms로 바꾼다."""
    dt = datetime(year, month, day, hour, minute, second, tzinfo=ZoneInfo("Asia/Seoul"))
    return int(dt.timestamp()) * 1000 + ms


def rule_of(engine):
    """엔진의 첫 규칙(roi-store 침입)."""
    return engine._rules[0]


# 기본 시나리오: track 7이 T0에 roi-store 진입 → T0+1000 start → T0+3000 에 밖으로 나감
# → clear_ms(2000) 뒤인 T0+5000 에 end (ended_at = T0+3000). 이 사이 update 주기(5000)는 오지 않음.
END_TS = T0 + 5000


def start_and_end_spans():
    """기본 시나리오의 프레임 구간들."""
    return [
        span(T0, T0 + 2900, [obj()]),
        span(T0 + 3000, END_TS, [obj(OUTSIDE_BBOX, conf=0.884)]),
    ]


# ---------- I-3 update ----------

def test_i3_update_after_5000ms_matches_sample():
    engine = make_engine()
    update_ts = EVENT_UPDATE["ts"]
    assert update_ts == T0 + 6000

    def objects(ts):
        return [obj(UPDATE_BBOX, conf=EVENT_UPDATE["conf"])] if ts == update_ts else [obj()]

    results = play(engine, span(T0, T0 + 6500, objects))
    events = events_of(results)

    assert [(e["state"], e["seq"], e["ts"]) for e in events] == [
        ("start", 0, T0 + 1000), ("update", 1, update_ts)]
    assert comparable(events[1]) == comparable(EVENT_UPDATE)  # seq 1, duration_ms 6000, bbox·conf는 그 프레임 값
    assert events[1]["event_id"] == events[0]["event_id"]
    # 4900ms 지난 프레임에서는 아직 update 없음 (정확히 5000ms 이상일 때만)
    assert all(out["events"] == [] for ts, out in results if T0 + 1000 < ts < update_ts)


def test_updates_repeat_every_5000ms_from_last_message():
    engine = make_engine()
    events = events_of(play(engine, span(T0, T0 + 16500, [obj()])))
    updates = of_state(events, "update")
    assert [(e["seq"], e["ts"], e["duration_ms"]) for e in updates] == [
        (1, T0 + 6000, 6000), (2, T0 + 11000, 11000), (3, T0 + 16000, 16000)]


def test_update_keeps_going_while_outside_roi():
    # 21123(=T0+5000)에 밖으로 나감 → T0+6000 에 update(밖의 bbox) → clear_ms 뒤 T0+7000 에 end
    engine = make_engine()
    events = events_of(play(
        engine,
        span(T0, T0 + 4900, [obj()]),
        span(T0 + 5000, T0 + 7000, [obj(OUTSIDE_BBOX, conf=0.884)]),
    ))
    assert [(e["state"], e["seq"], e["ts"]) for e in events] == [
        ("start", 0, T0 + 1000), ("update", 1, T0 + 6000), ("end", 2, T0 + 7000)]
    assert events[1]["bbox"] == OUTSIDE_BBOX and events[1]["ended_at"] is None
    assert events[2]["ended_at"] == T0 + 5000


def test_update_is_deferred_until_target_is_seen_again():
    # update 시점에 대상이 잠깐 안 보이면(track_lost_ms 이내) 보이는 첫 프레임에서 update
    engine = make_engine()
    events = events_of(play(
        engine,
        span(T0, T0 + 5800, [obj()]),
        span(T0 + 5900, T0 + 6300, []),
        span(T0 + 6400, T0 + 6600, [obj()]),
    ))
    updates = of_state(events, "update")
    assert [(e["seq"], e["ts"]) for e in updates] == [(1, T0 + 6400)]


# ---------- I-4 end (condition_cleared) ----------

def test_i4_end_matches_sample_with_three_updates_before():
    engine = make_engine()
    update_ts = EVENT_UPDATE["ts"]

    def inside(ts):
        return [obj(UPDATE_BBOX, conf=EVENT_UPDATE["conf"])] if ts == update_ts else [obj()]

    first_out = EVENT_END["ended_at"]
    end_ts = EVENT_END["ts"]
    assert first_out - T0 == 16377 and end_ts - first_out == 2000

    results = play(
        engine,
        span(T0, T0 + 16300, inside),                                         # ~ 032423 (밖으로 나가기 직전)
        span(first_out, end_ts, [obj(OUTSIDE_BBOX, conf=EVENT_END["conf"])]),  # 032500 ~ 034500 밖
    )
    events = events_of(results)

    assert [(e["state"], e["seq"], e["ts"]) for e in events] == [
        ("start", 0, T0 + 1000),
        ("update", 1, T0 + 6000),    # 022123
        ("update", 2, T0 + 11000),   # 027123
        ("update", 3, T0 + 16000),   # 032123
        ("end", 4, end_ts),
    ]
    assert comparable(events[1]) == comparable(EVENT_UPDATE)
    end = events[-1]
    assert comparable(end) == comparable(EVENT_END)
    assert (end["seq"], end["ended_at"], end["duration_ms"], end["end_reason"]) == (
        4, 1795445032500, 16377, "condition_cleared")
    assert len({e["event_id"] for e in events}) == 1
    # 밖에 clear_ms 미만으로 있는 동안에는 end가 없음
    assert all(out["events"] == [] for ts, out in results if first_out <= ts < end_ts)


# ---------- I-5 복귀 ----------

def test_i5_return_within_clear_ms_keeps_event_and_resets_outside_candidate():
    engine = make_engine()
    out = [obj(OUTSIDE_BBOX, conf=0.884)]
    results = play(
        engine,
        span(T0, T0 + 1900, [obj()]),
        span(T0 + 2000, T0 + 3500, out),     # 1500ms 밖 (clear_ms 2000 미만)
        span(T0 + 3600, T0 + 4000, [obj()]),  # 복귀 → ended_at 후보 취소
        span(T0 + 4100, T0 + 5900, out),     # 다시 1800ms 밖. 후보가 안 지워졌다면 여기서 end가 나옴
        span(T0 + 6000, T0 + 7000, [obj()]),
    )
    events = events_of(results)
    assert of_state(events, "end") == []
    assert [(e["state"], e["seq"]) for e in events] == [("start", 0), ("update", 1)]
    assert events[0]["event_id"] == events[1]["event_id"]
    assert events[1]["entered_at"] == T0 and events[1]["ts"] == T0 + 6000


# ---------- I-11 track_lost ----------

def test_i11_track_lost_ends_with_last_seen_values():
    engine = make_engine()
    last_bbox = [0.45, 0.31, 0.52, 0.88]  # 기준점 (0.485, 0.88): roi-store 안
    last_seen = T0 + 3000
    results = play(
        engine,
        span(T0, T0 + 2900, [obj()]),
        span(last_seen, last_seen, [obj(last_bbox, conf=0.77)]),
        span(T0 + 3100, T0 + 6000, []),
    )
    events = events_of(results)
    assert [(e["state"], e["seq"]) for e in events] == [("start", 0), ("end", 1)]
    end = events[1]
    assert end["end_reason"] == "track_lost"
    assert end["ended_at"] == last_seen
    assert end["ts"] == last_seen + 1500  # track_lost_ms(1500)에 도달한 첫 프레임
    assert end["duration_ms"] == last_seen - T0  # 마지막 관측 이후 시간은 넣지 않음
    assert end["bbox"] == last_bbox and end["conf"] == 0.77
    assert end["event_id"] == events[0]["event_id"]
    assert all(out["events"] == [] for ts, out in results if last_seen < ts < last_seen + 1500)


def test_track_lost_when_conf_drops_below_min_conf():
    # conf가 min_conf 미만(LOW_CONF)이면 안 보인 것으로 셈
    engine = make_engine()
    events = events_of(play(
        engine,
        span(T0, T0 + 1500, [obj()]),
        span(T0 + 1600, T0 + 4000, [obj(conf=LOW_CONF)]),
    ))
    end = of_state(events, "end")[0]
    assert (end["end_reason"], end["ended_at"], end["ts"]) == ("track_lost", T0 + 1500, T0 + 3000)


def test_ts_jump_ends_with_track_lost_and_does_not_restart_during_cooldown():
    engine = make_engine()
    jump = T0 + 3000 + 60000
    events = events_of(play(
        engine,
        span(T0, T0 + 3000, [obj()]),
        span(jump, jump + 5000, [obj()]),
    ))
    assert [(e["state"], e["end_reason"]) for e in events] == [("start", None), ("end", "track_lost")]
    assert events[1]["ended_at"] == T0 + 3000 and events[1]["ts"] == jump


# ---------- I-8 schedule_ended ----------

def test_i8_schedule_ended_at_first_frame_outside_schedule():
    enter = kst_ms(2026, 11, 24, 6, 59, 57)
    seven = kst_ms(2026, 11, 24, 7, 0)
    engine = make_engine()
    results = play(engine, span(enter, seven + 500, [obj()]))
    events = events_of(results)
    assert [(e["state"], e["seq"]) for e in events] == [("start", 0), ("end", 1)]
    end = events[1]
    assert end["end_reason"] == "schedule_ended"
    assert end["ts"] == end["ended_at"] == seven  # 07:00:00.000 프레임이 시간대 밖 첫 프레임
    assert end["entered_at"] == enter and end["duration_ms"] == 3000
    assert end["bbox"] == INSIDE_BBOX
    # 07:00 이후 시간대 밖에서는 같은 대상이 ROI 안에 있어도 새 이벤트가 없음
    assert all(out["events"] == [] for ts, out in results if ts > seven)


def test_schedule_ended_at_is_window_end_and_ts_is_first_frame_after_it():
    # 프레임이 07:00:00.050 에 처음 시간대 밖으로 나오는 경우: ended_at 은 07:00:00.000, ts 는 07:00:00.050
    enter = kst_ms(2026, 11, 24, 6, 59, 57, 50)
    seven = kst_ms(2026, 11, 24, 7, 0)
    engine = make_engine()
    results = play(engine, span(enter, seven + 550, [obj()]))
    events = events_of(results)
    assert [(e["state"], e["seq"]) for e in events] == [("start", 0), ("end", 1)]
    end = events[1]
    assert end["end_reason"] == "schedule_ended"
    assert end["ended_at"] == seven               # 구간의 끝 시각 (월요일 22:00 시작 → 화요일 07:00:00.000)
    assert end["ts"] == seven + 50                # 07:00 이후 첫 프레임
    assert end["entered_at"] == enter
    assert end["duration_ms"] == seven - enter == 2950  # 감시 시간 밖(07:00 이후)은 넣지 않음
    assert end["duration_ms"] != end["ts"] - enter
    assert end["bbox"] == INSIDE_BBOX and end["conf"] == 0.912  # bbox·conf 는 ts 프레임 기준


def test_schedule_ended_at_for_same_day_window():
    # 자정을 넘지 않는 구간(09:00~18:00)도 끝 시각이 ended_at
    config = copy.deepcopy(ROI_CONFIG)
    config["rois"][0]["rules"][0]["schedule"] = {
        "tz": "Asia/Seoul", "windows": [{"days": [1, 2, 3, 4, 5, 6, 7], "start": "09:00", "end": "18:00"}]}
    end_of_day = kst_ms(2026, 11, 23, 18, 0)
    engine = make_engine(config)
    events = events_of(play(engine, span(end_of_day - 2000, end_of_day + 700, [obj()], step=70)))
    end = of_state(events, "end")[0]
    assert end["end_reason"] == "schedule_ended"
    assert end["ended_at"] == end_of_day
    assert end["ts"] > end_of_day and end["ts"] - end_of_day < 70


def test_schedule_window_end_values():
    schedule = Schedule(ROI_CONFIG["rois"][0]["rules"][0]["schedule"])  # 매일 22:00~07:00
    tue_0700 = kst_ms(2026, 11, 24, 7, 0)
    assert schedule.window_end(kst_ms(2026, 11, 23, 23, 0)) == tue_0700       # 월요일 23:00 → 화요일 07:00
    assert schedule.window_end(kst_ms(2026, 11, 24, 2, 0)) == tue_0700        # 화요일 02:00 도 같은 구간
    assert schedule.window_end(kst_ms(2026, 11, 24, 6, 59, 59, 999)) == tue_0700
    assert schedule.window_end(kst_ms(2026, 11, 24, 7, 0)) is None            # 시간대 밖
    assert Schedule(None).window_end(kst_ms(2026, 11, 23, 14, 0)) is None     # schedule null → 끝 시각 없음
    monday_only = Schedule({"tz": "Asia/Seoul", "windows": [{"days": [1], "start": "22:00", "end": "07:00"}]})
    assert monday_only.window_end(kst_ms(2026, 11, 23, 23, 0)) == tue_0700
    assert monday_only.window_end(kst_ms(2026, 11, 24, 2, 0)) == tue_0700     # 시작한 날(월요일) 기준 구간
    assert monday_only.window_end(kst_ms(2026, 11, 24, 23, 0)) is None


def test_schedule_ended_uses_last_seen_values_when_target_not_in_frame():
    enter = kst_ms(2026, 11, 24, 6, 59, 57)
    seven = kst_ms(2026, 11, 24, 7, 0)
    engine = make_engine()
    events = events_of(play(engine, span(enter, seven - 100, [obj()]), span(seven + 50, seven + 50, [])))
    end = of_state(events, "end")[0]
    assert end["end_reason"] == "schedule_ended"
    assert end["ended_at"] == seven and end["ts"] == seven + 50
    assert end["bbox"] == INSIDE_BBOX and end["conf"] == 0.912


def test_schedule_null_never_ends_by_schedule():
    config = copy.deepcopy(ROI_CONFIG)
    config["rois"][0]["rules"][0]["schedule"] = None
    seven = kst_ms(2026, 11, 24, 7, 0)
    engine = make_engine(config)
    events = events_of(play(engine, span(seven - 2000, seven + 2000, [obj()])))
    assert of_state(events, "end") == []


# ---------- I-12 / I-13 쿨다운 ----------

def test_i12_reentry_within_cooldown_makes_no_event():
    engine = make_engine()
    results = play(
        engine,
        *start_and_end_spans(),
        span(END_TS + 100, END_TS + 9000, [obj()]),                         # 쿨다운(10000) 안에 재진입
        span(END_TS + 9100, END_TS + 11000, [obj(OUTSIDE_BBOX, conf=0.884)]),  # 쿨다운이 끝나기 전에 다시 나감
    )
    events = events_of(results)
    assert [(e["state"], e["seq"]) for e in events] == [("start", 0), ("end", 1)]
    assert events[1]["ts"] == END_TS


def test_i12_reentry_after_cooldown_starts_new_event():
    engine = make_engine()
    results = play(
        engine,
        *start_and_end_spans(),
        span(END_TS + 100, END_TS + 11500, [obj()]),  # 쿨다운 중 계속 ROI 안, 쿨다운이 끝나면 후보가 새로 시작
    )
    events = events_of(results)
    assert [(e["state"], e["seq"]) for e in events] == [("start", 0), ("end", 1), ("start", 0)]
    first, _end, second = events
    assert second["event_id"] != first["event_id"]
    assert second["entered_at"] == END_TS + 10000   # 쿨다운이 끝난 첫 프레임부터 셈
    assert second["started_at"] == END_TS + 11000
    # 쿨다운이 끝나는 ts 바로 전 프레임까지는 후보도 만들지 않음
    assert all(out["events"] == [] for ts, out in results if END_TS < ts < END_TS + 11000)


def test_cooldown_applies_after_track_lost_too():
    engine = make_engine()
    lost_ts = T0 + 3000 + 1500
    events = events_of(play(
        engine,
        span(T0, T0 + 3000, [obj()]),
        span(T0 + 3100, lost_ts, []),
        span(lost_ts + 100, lost_ts + 9000, [obj()]),
    ))
    assert [(e["state"], e["end_reason"]) for e in events] == [("start", None), ("end", "track_lost")]


def test_i13_other_track_is_independent_of_cooldown():
    engine = make_engine()
    both = [obj(), obj(OTHER_INSIDE_BBOX, track_id=8)]
    events = events_of(play(
        engine,
        span(T0, T0 + 2900, [obj()]),
        span(T0 + 3000, END_TS, [obj(OUTSIDE_BBOX, conf=0.884)]),
        span(END_TS + 100, END_TS + 3000, both),  # track 7은 쿨다운 중, track 8은 처음 진입
    ))
    after_end = events[2:]
    assert [(e["state"], e["track_id"]) for e in after_end] == [("start", 8)]
    assert after_end[0]["entered_at"] == END_TS + 100
    assert after_end[0]["started_at"] == END_TS + 1100


# ---------- 한 프레임 다중 이벤트 순서 ----------

def test_events_in_one_frame_follow_roi_order_then_track_id():
    config = copy.deepcopy(ROI_CONFIG)
    rois = {roi["roi_id"]: roi for roi in config["rois"]}
    rois["roi-full"]["rules"] = [{"type": "intrusion", "min_ms": 1000, "clear_ms": 2000, "schedule": None}]
    config["rois"] = [rois["roi-full"], rois["roi-store"], rois["roi-entrance"]]  # 설정 순서: full → store
    engine = make_engine(config)

    frame_objects = [obj(OTHER_INSIDE_BBOX, track_id=8), obj(track_id=7)]  # 입력 순서는 8, 7
    results = play(engine, span(T0, T0 + 1000, frame_objects))
    events = events_of(results)
    assert [(e["roi_id"], e["track_id"]) for e in events] == [
        ("roi-full", 7), ("roi-full", 8), ("roi-store", 7), ("roi-store", 8)]
    assert all(e["state"] == "start" for e in events)


def test_start_and_update_in_same_frame_are_ordered_by_track_id():
    # track 9는 T0 에 진입해 T0+6000 에 update, track 7은 T0+5000 에 진입해 T0+6000 에 start
    nine = obj(OTHER_INSIDE_BBOX, track_id=9)
    engine = make_engine()
    results = play(
        engine,
        span(T0, T0 + 4900, [nine]),
        span(T0 + 5000, T0 + 6000, [nine, obj(track_id=7)]),
    )
    frame_events = dict(results)[T0 + 6000]["events"]
    assert [(e["track_id"], e["state"]) for e in frame_events] == [(7, "start"), (9, "update")]


def test_end_events_in_one_frame_are_ordered_by_track_id():
    both_inside = [obj(OTHER_INSIDE_BBOX, track_id=8), obj(track_id=7)]
    both_outside = [obj(OUTSIDE_BBOX, track_id=8, conf=0.884), obj(OUTSIDE_BBOX, track_id=7, conf=0.884)]
    engine = make_engine()
    results = play(engine, span(T0, T0 + 2900, both_inside), span(T0 + 3000, T0 + 5000, both_outside))
    frame_events = dict(results)[T0 + 5000]["events"]
    assert [(e["track_id"], e["state"]) for e in frame_events] == [(7, "end"), (8, "end")]


# ---------- 상태 정리 ----------

def test_expired_candidates_are_removed():
    engine = make_engine()
    ghosts = [obj(track_id=100 + i) for i in range(50)]
    play(engine, [(T0, ghosts)])
    assert rule_of(engine).state_counts()["candidates"] == 50
    play(engine, [(T0 + 1600, [])])  # track_lost_ms(1500)를 넘기면 후보 폐기
    assert rule_of(engine).state_counts() == {"candidates": 0, "active": 0, "cooldowns": 0}


def test_cooldown_and_active_states_are_removed_when_finished():
    engine = make_engine()
    play(engine, span(T0, T0 + 1500, [obj()]))
    assert rule_of(engine).state_counts() == {"candidates": 0, "active": 1, "cooldowns": 0}

    play(engine, span(T0 + 1600, T0 + 3000, []))  # track_lost 로 end
    assert rule_of(engine).state_counts() == {"candidates": 0, "active": 0, "cooldowns": 1}

    lost_ts = T0 + 1500 + 1500
    play(engine, span(T0 + 3100, lost_ts + 9900, []))  # 쿨다운(10000)이 끝나기 직전
    assert rule_of(engine).state_counts()["cooldowns"] == 1
    play(engine, [(lost_ts + 10000, [])])
    assert rule_of(engine).state_counts() == {"candidates": 0, "active": 0, "cooldowns": 0}


def test_many_short_visits_do_not_grow_state():
    engine = make_engine()
    ts = T0
    for visit in range(30):
        track_id = 200 + visit
        play(engine, span(ts, ts + 1500, [obj(track_id=track_id)]))   # start 후
        ts += 1600
        play(engine, span(ts, ts + 3000, []))                         # track_lost
        ts += 3100
    play(engine, [(ts + 20000, [])])
    assert rule_of(engine).state_counts() == {"candidates": 0, "active": 0, "cooldowns": 0}
