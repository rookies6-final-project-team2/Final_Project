"""쓰러짐 판정 단위 테스트. 실행: engine/ 폴더에서 `python -m pytest -q`

기준: rule_module.md 3장 "쓰러짐 (3.30)", roi_cam1.json의 roi-full
(aspect_ratio_min 1.2, hold_ms 2000, clear_ms 3000, schedule null), samples/event_fall_start.json
"""
import copy
import json
import logging
import uuid
from pathlib import Path

import pytest

from app.rules import RuleEngine
from app.rules.engine import INVALID_SIZE_LOG_EVERY
from app.rules.fall import EDGE_MARGIN, FallRule, pixel_aspect_ratio, touches_frame_edge

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples"
ROI_CONFIG = json.loads((SAMPLES / "roi_cam1.json").read_text(encoding="utf-8"))
EVENT_FALL_START = json.loads((SAMPLES / "event_fall_start.json").read_text(encoding="utf-8"))

# 엔진 발행부가 붙이는 필드와 event_id는 비교에서 뺌 (rule_module.md 2.2).
# 샘플 위치는 roi-store(침입, 22:00~07:00) 안이고 F0는 23:45 KST라 침입 이벤트도 같이 생겨 event_id 순서가 고정되지 않음
PUBLISHER_FIELDS = ("schema_version", "config_source", "config_version", "snapshot", "frame_objects")
FIRST_EVENT_ID = EVENT_FALL_START["event_id"]

FULL = next(roi for roi in ROI_CONFIG["rois"] if roi["roi_id"] == "roi-full")
FALL = next(rule for rule in FULL["rules"] if rule["type"] == "fall")
RATIO_MIN = FALL["aspect_ratio_min"]  # 1.2
HOLD_MS = FALL["hold_ms"]  # 2000
CLEAR_MS = FALL["clear_ms"]  # 3000
TRACK_LOST_MS = ROI_CONFIG["common"]["track_lost_ms"]  # 1500
COOLDOWN_MS = ROI_CONFIG["common"]["cooldown_ms"]  # 10000
MIN_CONF = ROI_CONFIG["common"]["min_conf"]

F0 = EVENT_FALL_START["entered_at"]  # 1795445100000
STEP = 100
W, H = 1280, 720
TRACK = EVENT_FALL_START["track_id"]  # 12
LYING = EVENT_FALL_START["bbox"]  # 픽셀 비율 약 2.31
CONF = EVENT_FALL_START["conf"]
STANDING = [0.58, 0.4, 0.64, 0.8603]  # 같은 자리에 선 자세, 픽셀 비율 약 0.23

# roi-full을 화면 왼쪽 절반으로 줄인 설정 (누워 있어도 되는 영역을 뺀 경우)
LEFT_HALF = [[0, 0], [0.5, 0], [0.5, 1], [0, 1]]
LYING_LEFT = [0.1, 0.7211, 0.2808, 0.8603]  # 기준점 x 0.19: 줄인 roi-full 안, 픽셀 비율 약 2.31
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


def obj(bbox=LYING, track_id=TRACK, conf=CONF):
    """탐지 객체 1개."""
    return {"track_id": track_id, "class": "person", "conf": conf, "bbox": list(bbox)}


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


def test_sample_bbox_is_lying_in_pixels():
    """샘플 bbox는 1280x720에서 픽셀 비율이 기준 이상이다."""
    assert pixel_aspect_ratio(LYING, W, H) == pytest.approx(2.31, abs=0.01)
    assert pixel_aspect_ratio(STANDING, W, H) < RATIO_MIN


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


def test_ratio_boundary():
    """픽셀 비율이 정확히 aspect_ratio_min이면 조건 만족(>=), 조금 작으면 불만족.

    부동소수 오차가 없도록 1200x1000과 0.25·0.75 좌표를 씀: 가로 600px / 세로 500px = 1.2
    """
    exact = [0.25, 0.25, 0.75, 0.75]
    below = [0.25, 0.25, 0.749, 0.75]
    assert pixel_aspect_ratio(exact, 1200, 1000) == RATIO_MIN
    assert pixel_aspect_ratio(below, 1200, 1000) < RATIO_MIN

    events = play(make_engine(), span(F0, F0 + HOLD_MS, [obj(exact)]), width=1200, height=1000)
    assert [(ts, e["state"]) for ts, e in events] == [(F0 + HOLD_MS, "start")]
    assert play(make_engine(), span(F0, F0 + HOLD_MS * 3, [obj(below)]), width=1200, height=1000) == []


def test_pixel_ratio_not_normalized():
    """비율은 정규화 좌표가 아니라 픽셀 기준으로 계산한다."""
    # 정규화 비율 0.8(가로 0.2 / 세로 0.25) → 1280x720에서 픽셀 비율 약 1.42: 쓰러짐
    wide_in_pixels = [0.4, 0.5, 0.6, 0.75]
    assert (0.6 - 0.4) / (0.75 - 0.5) < RATIO_MIN
    events = play(make_engine(), span(F0, F0 + HOLD_MS, [obj(wide_in_pixels)]))
    assert [(ts, e["state"]) for ts, e in events] == [(F0 + HOLD_MS, "start")]

    # 정규화 비율 1.3(가로 0.13 / 세로 0.1) → 세로 화면 720x1280에서 픽셀 비율 약 0.73: 쓰러짐 아님
    wide_normalized = [0.4, 0.6, 0.53, 0.7]
    assert (0.53 - 0.4) / (0.7 - 0.6) >= RATIO_MIN
    assert play(make_engine(), span(F0, F0 + HOLD_MS * 3, [obj(wide_normalized)]), width=720, height=1280) == []


def test_condition_broken_before_start_discards_candidate():
    """start 전에 일어나면(비율 미만) 후보를 바로 버리고, 다시 누운 프레임부터 새로 센다."""
    events = play(
        make_engine(),
        span(F0, F0 + 1500, [obj()]),
        span(F0 + 1600, F0 + 1600, [obj(STANDING)]),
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
        span(start_ts + 100, start_ts + 100 + CLEAR_MS - 200, [obj(STANDING)]),  # 2800ms 동안 일어남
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
        span(up, up + CLEAR_MS + 500, [obj(STANDING)]),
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


CORNER = [0.89, 0.90, 0.98, 1.00]  # 영상 시험 오탐(E02_044): 오른쪽 아래 모서리에서 잘린 bbox, 픽셀 비율 약 1.6


@pytest.mark.parametrize("bbox, expected", [
    (CORNER, True),
    ([0.0, 0.3, 0.3, 0.6], True),  # 왼쪽
    ([0.3, 0.0, 0.6, 0.2], True),  # 위
    ([0.7, 0.3, 1.0, 0.6], True),  # 오른쪽
    ([0.3, 0.8, 0.6, 1.0], True),  # 아래
    ([EDGE_MARGIN, 0.3, 0.5, 0.6], True),  # 여유값과 같으면 닿음(<=)
    ([EDGE_MARGIN + 0.001, 0.3, 0.5, 0.6], False),
    ([0.3, 0.3, 1 - EDGE_MARGIN - 0.001, 1 - EDGE_MARGIN - 0.001], False),
    (LYING, False),
])
def test_touches_frame_edge(bbox, expected):
    """bbox의 한 변이라도 화면 끝에서 EDGE_MARGIN 안쪽이면 가장자리에 닿은 것."""
    assert touches_frame_edge(bbox) is expected


def test_edge_bbox_is_not_condition():
    """가장자리에 닿은 bbox는 비율이 기준 이상이어도 쓰러짐 조건이 아니다(영상 시험 오탐, 12/12)."""
    assert pixel_aspect_ratio(CORNER, W, H) >= RATIO_MIN
    assert play(make_engine(), span(F0, F0 + HOLD_MS * 3, [obj(CORNER)])) == []


def test_edge_before_start_discards_candidate():
    """start 전에 가장자리에 닿으면 조건 깨짐과 같이 후보를 버리고, 다시 안쪽에서 누운 프레임부터 센다."""
    events = play(
        make_engine(),
        span(F0, F0 + 1500, [obj()]),
        span(F0 + 1600, F0 + 1600, [obj(CORNER)]),
        span(F0 + 1700, F0 + 1700 + HOLD_MS, [obj()]),
    )
    assert [(ts, e["state"]) for ts, e in events] == [(F0 + 1700 + HOLD_MS, "start")]
    assert events[0][1]["entered_at"] == F0 + 1700


def test_edge_while_active_ends_condition_cleared():
    """진행 중 가장자리에 닿은 상태가 clear_ms 이상이면 condition_cleared. ended_at = 처음 닿은 프레임."""
    start_ts = F0 + HOLD_MS
    edge = start_ts + 100
    events = play(
        make_engine(),
        span(F0, start_ts, [obj()]),
        span(edge, edge + CLEAR_MS, [obj(CORNER)]),
    )
    assert [(ts, e["state"]) for ts, e in events] == [(start_ts, "start"), (edge + CLEAR_MS, "end")]
    assert events[1][1]["end_reason"] == "condition_cleared"
    assert events[1][1]["ended_at"] == edge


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
        span(up, end_ts, [obj(STANDING)]),
        span(end_ts + 100, cooldown_end + HOLD_MS, [obj()]),
    )
    states = [(ts, e["state"]) for ts, e in events]
    assert states == [(start_ts, "start"), (end_ts, "end"), (cooldown_end + HOLD_MS, "start")]
    second = events[2][1]
    assert second["entered_at"] == cooldown_end
    assert second["event_id"] != events[0][1]["event_id"]
    assert second["seq"] == 0


@pytest.mark.parametrize("width,height", [(None, None), (0, 720), (1280, 0), (-1, 720)])
def test_missing_frame_size_is_not_condition(width, height):
    """width·height가 없거나 0 이하면 조건 불만족: 이벤트 없음."""
    assert play(make_engine(), span(F0, F0 + HOLD_MS * 3, [obj()]), width=width, height=height) == []


def test_missing_frame_size_warns_first_then_every_n(caplog):
    """width·height가 잘못된 프레임은 카메라당 처음 1번, 이후 INVALID_SIZE_LOG_EVERY 프레임마다 경고."""
    engine = make_engine()
    with caplog.at_level(logging.WARNING, logger="app.rules.engine"):
        for i in range(INVALID_SIZE_LOG_EVERY + 1):
            engine.process(frame(F0 + i * STEP, [obj()], width=None, height=None, seq=i))
        engine.process(frame(F0 + 10 ** 6, [obj()]))  # 정상 프레임은 경고 없음
    warnings = [r for r in caplog.records if "width·height" in r.getMessage()]
    assert len(warnings) == 2


def test_fall_rule_registered_from_config():
    """roi_cam1.json의 roi-full 쓰러짐 규칙이 엔진에 등록되고 rule 필드에 기준값이 들어간다."""
    rule = fall_rule(make_engine())
    assert rule.roi_id == "roi-full"
    assert (rule.aspect_ratio_min, rule.hold_ms, rule.clear_ms) == (RATIO_MIN, HOLD_MS, CLEAR_MS)
