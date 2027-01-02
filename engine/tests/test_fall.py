"""쓰러짐 판정 단위 테스트. 실행: engine/ 폴더에서 `python -m pytest -q`

기준: rule_module.md 3장 "쓰러짐 (3.30)", roi_cam1.json의 roi-full
(hold_ms 2000, clear_ms 3000, schedule null), samples/event_fall_start.json.
조건은 탐지 모델 클래스 fall(1/2, v7). bbox 모양은 보지 않는다.
"""
import copy
import json
import uuid
from pathlib import Path

import pytest

from app.rules import RuleEngine
from app.rules.fall import FallRule

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples"
ROI_CONFIG = json.loads((SAMPLES / "roi_cam1.json").read_text(encoding="utf-8"))
EVENT_FALL_START = json.loads((SAMPLES / "event_fall_start.json").read_text(encoding="utf-8"))

# 엔진 발행부가 붙이는 필드와 event_id는 비교에서 뺌 (rule_module.md 2.2).
# 샘플 위치는 roi-store(침입, 22:00~07:00) 안이고 F0는 23:45 KST라 침입 이벤트도 같이 생겨 event_id 순서가 고정되지 않음
PUBLISHER_FIELDS = ("schema_version", "config_source", "config_version", "snapshot", "frame_objects")
FIRST_EVENT_ID = EVENT_FALL_START["event_id"]

FULL = next(roi for roi in ROI_CONFIG["rois"] if roi["roi_id"] == "roi-full")
FALL = next(rule for rule in FULL["rules"] if rule["type"] == "fall")
HOLD_MS = FALL["hold_ms"]  # 2000
CLEAR_MS = FALL["clear_ms"]  # 3000
TRACK_LOST_MS = ROI_CONFIG["common"]["track_lost_ms"]  # 1500
COOLDOWN_MS = ROI_CONFIG["common"]["cooldown_ms"]  # 10000
MIN_CONF = ROI_CONFIG["common"]["min_conf"]

F0 = EVENT_FALL_START["entered_at"]  # 1795445100000
STEP = 100
W, H = 1280, 720
TRACK = EVENT_FALL_START["track_id"]  # 12
LYING = EVENT_FALL_START["bbox"]  # 가로로 긴 누운 자세
CONF = EVENT_FALL_START["conf"]
STANDING = [0.58, 0.4, 0.64, 0.8603]  # 같은 자리에 선 자세 (class person)

# roi-full을 화면 왼쪽 절반으로 줄인 설정 (누워 있어도 되는 영역을 뺀 경우)
LEFT_HALF = [[0, 0], [0.5, 0], [0.5, 1], [0, 1]]
LYING_LEFT = [0.1, 0.7211, 0.2808, 0.8603]  # 기준점 x 0.19: 줄인 roi-full 안
LYING_RIGHT = LYING  # 기준점 x 0.61: 줄인 roi-full 밖


@pytest.fixture(autouse=True)
def sequential_uuid(monkeypatch):
    """uuid.uuid4()가 첫 값은 샘플 event_id, 이후는 1씩 늘어나는 값을 돌려주게 한다."""
    base = int(FIRST_EVENT_ID.replace("-", ""), 16)
    counter = iter(range(10 ** 6))
    monkeypatch.setattr(uuid, "uuid4", lambda: uuid.UUID(int=base + next(counter)))


def make_engine(config=None):
    """roi_cam1.json 기준 RuleEngine을 만든다."""
    return RuleEngine("cam1", copy.deepcopy(config or ROI_CONFIG))


def shrunk_config():
    """roi-full 다각형만 화면 왼쪽 절반으로 바꾼 설정."""
    config = copy.deepcopy(ROI_CONFIG)
    next(r for r in config["rois"] if r["roi_id"] == "roi-full")["polygon"] = LEFT_HALF
    return config


def obj(bbox=LYING, track_id=TRACK, conf=CONF, cls="fall"):
    """탐지 객체 1개. 기본은 fall 클래스로 검출된 누운 사람."""
    return {"track_id": track_id, "class": cls, "conf": conf, "bbox": list(bbox)}


def standing():
    """같은 트랙이 일어나 person 클래스로 검출된 객체."""
    return obj(STANDING, cls="person")


def frame(ts, objects, width=W, height=H, seq=0):
    """FrameInput 1개."""
    return {"frame_seq": seq, "ts": ts, "ts_source": "ntp", "width": width, "height": height, "objects": objects}


def span(start, end, objects, step=STEP):
    """start~end(포함)를 step 간격으로 나눈 (ts, objects) 목록."""
    return [(ts, objects) for ts in range(start, end + 1, step)]


def play(engine, *spans, width=W, height=H):
    """구간들을 이어서 처리하고 쓰러짐 이벤트를 (ts, event) 목록으로 돌려준다."""
    frames = [item for one in spans for item in one]
    found = []
    for seq, (ts, objects) in enumerate(frames):
        out = engine.process(frame(ts, objects, width, height, seq))
        found.extend((ts, e) for e in out["events"] if e["type"] == "fall")
    return found


def comparable(message):
    """엔진 발행부 필드와 event_id를 뺀 사본."""
    return {k: v for k, v in message.items() if k not in PUBLISHER_FIELDS and k != "event_id"}


def fall_rule(engine):
    """엔진 안의 roi-full 쓰러짐 규칙."""
    return next(rule for rule in engine._rules if isinstance(rule, FallRule))


def test_start_matches_sample():
    """조건을 hold_ms 채운 프레임에서 start 1번. 필드가 event_fall_start.json과 같다."""
    events = play(make_engine(), span(F0, F0 + HOLD_MS + 1000, [obj()]))
    assert [(ts, e["state"]) for ts, e in events] == [(F0 + HOLD_MS, "start")]
    expected = comparable(EVENT_FALL_START)
    assert comparable(events[0][1]) == expected


def test_hold_ms_boundary():
    """조건 유지 시간이 hold_ms 미만이면 없고, 같아지는 프레임(>=)에서 start."""
    engine = make_engine()
    timeline = [F0, F0 + 1000, F0 + HOLD_MS - 1, F0 + HOLD_MS]
    events = play(engine, [(ts, [obj()]) for ts in timeline])
    assert [(ts, e["state"]) for ts, e in events] == [(F0 + HOLD_MS, "start")]
    assert events[0][1]["entered_at"] == F0
    assert events[0][1]["duration_ms"] == HOLD_MS


def test_person_class_is_not_condition():
    """가로로 긴 박스라도 person 클래스면 쓰러짐 조건이 아니다(bbox 비율은 보지 않음)."""
    assert play(make_engine(), span(F0, F0 + HOLD_MS * 3, [obj(cls="person")])) == []


def test_fall_class_with_upright_box_is_condition():
    """정면·위에서 본 쓰러짐처럼 세로로 긴 박스라도 fall 클래스면 start (CAUCAFall에서 규칙이 놓치던 경우)."""
    events = play(make_engine(), span(F0, F0 + HOLD_MS, [obj(STANDING)]))
    assert [(ts, e["state"]) for ts, e in events] == [(F0 + HOLD_MS, "start")]


def test_fall_class_at_frame_edge_is_condition():
    """화면 가장자리에 닿은 fall 박스도 조건을 만족한다(잘린 박스 비율 오탐용 가장자리 제외는 없앰)."""
    corner = [0.89, 0.90, 0.98, 1.00]
    events = play(make_engine(), span(F0, F0 + HOLD_MS, [obj(corner)]))
    assert [(ts, e["state"]) for ts, e in events] == [(F0 + HOLD_MS, "start")]


@pytest.mark.parametrize("width,height", [(None, None), (0, 720)])
def test_frame_size_not_needed(width, height):
    """클래스만 보므로 width·height가 없어도 판정한다."""
    events = play(make_engine(), span(F0, F0 + HOLD_MS, [obj()]), width=width, height=height)
    assert [(ts, e["state"]) for ts, e in events] == [(F0 + HOLD_MS, "start")]


def test_missing_class_is_not_condition():
    """class가 없는 객체는 쓰러짐 조건이 아니다."""
    plain = {"track_id": TRACK, "conf": CONF, "bbox": list(LYING)}
    assert play(make_engine(), span(F0, F0 + HOLD_MS * 3, [plain])) == []


def test_condition_broken_before_start_discards_candidate():
    """start 전에 일어나면(person 클래스) 후보를 바로 버리고, 다시 누운 프레임부터 새로 센다."""
    events = play(
        make_engine(),
        span(F0, F0 + 1500, [obj()]),
        span(F0 + 1600, F0 + 1600, [standing()]),
        span(F0 + 1700, F0 + 1700 + HOLD_MS, [obj()]),
    )
    assert [(ts, e["state"]) for ts, e in events] == [(F0 + 1700 + HOLD_MS, "start")]
    assert events[0][1]["entered_at"] == F0 + 1700


def test_unseen_or_low_conf_before_start_is_not_condition_break():
    """start 전에 안 보이거나 conf < min_conf인 프레임은 조건 깨짐이 아니라 시작 전 트랙 소실 규칙을 따른다."""
    low_conf = round(MIN_CONF - 0.01, 2)
    events = play(
        make_engine(),
        span(F0, F0 + 800, [obj()]),
        span(F0 + 900, F0 + 1200, [obj(conf=low_conf)]),  # 판정 대상 아님 = 안 보임
        span(F0 + 1300, F0 + 1700, []),  # 안 보임 (마지막으로 본 F0+800부터 900ms, track_lost_ms 이내)
        span(F0 + 1800, F0 + HOLD_MS, [obj()]),
    )
    assert [(ts, e["state"]) for ts, e in events] == [(F0 + HOLD_MS, "start")]
    assert events[0][1]["entered_at"] == F0


def test_unseen_longer_than_track_lost_before_start_resets():
    """start 전에 track_lost_ms를 넘게 안 보이면 후보를 버리고 새 entered_at으로 센다."""
    back = F0 + 500 + TRACK_LOST_MS + 100
    events = play(
        make_engine(),
        span(F0, F0 + 500, [obj()]),
        span(back, back + HOLD_MS, [obj()]),
    )
    assert [(ts, e["state"]) for ts, e in events] == [(back + HOLD_MS, "start")]
    assert events[0][1]["entered_at"] == back


def test_lie_again_within_clear_ms_continues_event():
    """일어났다가 clear_ms 안에 다시 누우면 end 없이 같은 event_id로 update가 이어진다."""
    start_ts = F0 + HOLD_MS
    events = play(
        make_engine(),
        span(F0, start_ts, [obj()]),
        span(start_ts + 100, start_ts + 100 + CLEAR_MS - 200, [standing()]),  # 2800ms 동안 일어남
        span(start_ts + CLEAR_MS, start_ts + 6000, [obj()]),
    )
    states = [(ts, e["state"]) for ts, e in events]
    assert states == [(start_ts, "start"), (start_ts + 5000, "update")]
    assert len({e["event_id"] for _ts, e in events}) == 1
    assert events[1][1]["seq"] == 1


def test_clear_ms_elapsed_ends_condition_cleared():
    """일어난 상태가 clear_ms 이상이면 condition_cleared. ended_at = 일어난 첫 프레임."""
    start_ts = F0 + HOLD_MS
    up = start_ts + 100
    events = play(
        make_engine(),
        span(F0, start_ts, [obj()]),
        span(up, up + CLEAR_MS + 500, [standing()]),
    )
    assert [(ts, e["state"]) for ts, e in events] == [(start_ts, "start"), (up + CLEAR_MS, "end")]
    end = events[1][1]
    assert end["end_reason"] == "condition_cleared"
    assert end["ended_at"] == up
    assert end["duration_ms"] == up - F0
    assert end["bbox"] == STANDING
    assert end["seq"] == 1


def test_outside_roi_full_no_event():
    """줄인 roi-full 밖에 누우면 이벤트가 없고, 안에 누우면 start."""
    assert play(make_engine(shrunk_config()), span(F0, F0 + HOLD_MS * 3, [obj(LYING_RIGHT)])) == []
    events = play(make_engine(shrunk_config()), span(F0, F0 + HOLD_MS, [obj(LYING_LEFT)]))
    assert [(ts, e["state"]) for ts, e in events] == [(F0 + HOLD_MS, "start")]


def test_leaving_roi_while_active_ends_condition_cleared():
    """진행 중 누운 채로 ROI 밖으로 옮겨져도 조건 깨짐으로 보고 clear_ms 뒤 condition_cleared."""
    start_ts = F0 + HOLD_MS
    out = start_ts + 100
    events = play(
        make_engine(shrunk_config()),
        span(F0, start_ts, [obj(LYING_LEFT)]),
        span(out, out + CLEAR_MS, [obj(LYING_RIGHT)]),
    )
    assert [(ts, e["state"]) for ts, e in events] == [(start_ts, "start"), (out + CLEAR_MS, "end")]
    assert events[1][1]["end_reason"] == "condition_cleared"
    assert events[1][1]["ended_at"] == out


def test_track_lost_while_active():
    """진행 중 track_lost_ms 동안 안 보이면 track_lost. ended_at·bbox·conf = 마지막으로 본 프레임."""
    start_ts = F0 + HOLD_MS
    events = play(
        make_engine(),
        span(F0, start_ts, [obj()]),
        span(start_ts + 100, start_ts + TRACK_LOST_MS + 500, []),
    )
    assert [(ts, e["state"]) for ts, e in events] == [(start_ts, "start"), (start_ts + TRACK_LOST_MS, "end")]
    end = events[1][1]
    assert end["end_reason"] == "track_lost"
    assert end["ended_at"] == start_ts
    assert end["bbox"] == LYING and end["conf"] == CONF


def test_cooldown_after_end():
    """end 메시지 ts부터 cooldown_ms 동안은 다시 누워도 후보를 만들지 않고, 지나면 새 이벤트."""
    start_ts = F0 + HOLD_MS
    up = start_ts + 100
    end_ts = up + CLEAR_MS
    cooldown_end = end_ts + COOLDOWN_MS
    events = play(
        make_engine(),
        span(F0, start_ts, [obj()]),
        span(up, end_ts, [standing()]),
        span(end_ts + 100, cooldown_end + HOLD_MS, [obj()]),
    )
    states = [(ts, e["state"]) for ts, e in events]
    assert states == [(start_ts, "start"), (end_ts, "end"), (cooldown_end + HOLD_MS, "start")]
    second = events[2][1]
    assert second["entered_at"] == cooldown_end
    assert second["event_id"] != events[0][1]["event_id"]
    assert second["seq"] == 0


def test_fall_rule_registered_from_config():
    """roi_cam1.json의 roi-full 쓰러짐 규칙이 엔진에 등록되고 rule 필드에 기준값이 들어간다."""
    rule = fall_rule(make_engine())
    assert rule.roi_id == "roi-full"
    assert (rule.hold_ms, rule.clear_ms) == (HOLD_MS, CLEAR_MS)
