"""ROI 설정 교체 시 이벤트 종료와 판정 상태 검증 (MQTT 규격서 3.2 · 3.4)."""
import json
from pathlib import Path

import pytest

from app.rules import RuleEngine

SAMPLE = Path(__file__).resolve().parents[2] / "docs/interface/samples/roi_cam1_trespass03.json"
T0 = 1795445016123
DOOR = [0.55, 0.2, 0.60, 0.50]  # 문턱 안, 대문 앞 배회 영역 밖


def config():
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def process(engine, ms, tracks=(7,), bbox=DOOR, source="ntp", cls="person"):
    return engine.process({
        "ts": T0 + ms, "ts_source": source, "width": 1280, "height": 720,
        "objects": [{"track_id": tid, "class": cls, "conf": 0.9, "bbox": bbox} for tid in tracks],
    })


def test_change_ends_all_rules_once_with_previous_event_details():
    engine = RuleEngine("cam1", config())
    # fall로 검출된 대상의 기준점이 문턱과 대문 앞에 모두 들어간다.
    bbox = [0.4, 0.45, 0.75, 0.57]
    last = {}
    for ms in range(0, 30001, 500):
        out = process(engine, ms, bbox=bbox, source="recv" if ms == 30000 else "ntp", cls="fall")
        for event in out["events"]:
            last[event["type"]] = event
    assert engine.active_count() == 3
    assert last["intrusion"]["state"] == last["fall"]["state"] == "update"

    new = config()
    new["rois"] = []
    ended = engine.update_config(new, T0 + 30000)
    assert [e["type"] for e in ended] == ["loitering", "intrusion", "fall"]
    for end in ended:
        previous = last[end["type"]]
        assert end["state"] == "end" and end["end_reason"] == "config_changed"
        assert end["event_id"] == previous["event_id"]
        assert end["seq"] == previous["seq"] + 1
        assert end["ts"] == end["ended_at"] == T0 + 30000
        assert end["ts_source"] == "recv"
        assert end["rule"] == previous["rule"]
        assert end["bbox"] == bbox and end["conf"] == 0.9
    assert engine.active_count() == 0
    out = process(engine, 30500, bbox=bbox)
    assert out["objects"][0]["roi_ids"] == [] and out["events"] == []
    assert engine.update_config(config(), T0 + 30500) == []
    assert engine.close_all(T0 + 30500) == []


def test_disabling_roi_ends_tracks_in_order_and_keeps_roi_ids():
    engine = RuleEngine("cam1", config())
    process(engine, 0, (9, 7))
    process(engine, 500, (9, 7))
    disabled = config()
    disabled["rois"][1]["enabled"] = False
    ended = engine.update_config(disabled, T0 + 550)
    assert [e["track_id"] for e in ended] == [7, 9]
    assert all(e["ts"] == e["ended_at"] == T0 + 550 for e in ended)
    assert engine.close_all(T0 + 550) == []
    for ms in (600, 1100):
        out = process(engine, ms)
        assert out["objects"][0]["roi_ids"] == ["roi-door", "roi-full"]
        assert out["events"] == []


def mixed_state():
    """문턱 침입 규칙에 진행(7), 후보(8), 쿨다운(9)이 동시에 있는 상태."""
    engine = RuleEngine("cam1", config())
    process(engine, 0, (9,))
    process(engine, 500, (9,))
    process(engine, 1500, (7,))
    start, end = process(engine, 2000, (7, 8))["events"]
    assert (start["track_id"], start["state"]) == (7, "start")
    assert (end["track_id"], end["end_reason"]) == (9, "track_lost")
    return engine, start


def test_change_clears_candidates_active_and_cooldowns():
    engine, start = mixed_state()
    new = config()
    new["common"]["cooldown_ms"] = 5000
    (end,) = engine.update_config(new, T0 + 2000)
    assert end["event_id"] == start["event_id"]
    assert end["rule"]["cooldown_ms"] == 10000
    assert engine.active_count() == 0

    # 이전 후보 시간도, 기존 종료 또는 설정 변경으로 생긴 쿨다운도 이어지지 않는다.
    for ms in (2100, 2500):
        assert process(engine, ms, (7, 8, 9))["events"] == []
    starts = process(engine, 2600, (7, 8, 9))["events"]
    assert [e["track_id"] for e in starts] == [7, 8, 9]
    assert all(e["state"] == "start" and e["entered_at"] == T0 + 2100 for e in starts)
    assert all(e["rule"]["cooldown_ms"] == 5000 for e in starts)
    assert starts[0]["event_id"] != start["event_id"]


def test_failed_last_rule_keeps_previous_geometry_and_all_states():
    engine, start = mixed_state()
    broken = config()
    broken["common"]["min_conf"] = 0.99
    broken["rois"][1]["polygon"] = [[0, 0], [0.2, 0], [0.2, 1], [0, 1]]
    del broken["rois"][2]["rules"][0]["hold_ms"]  # 앞 규칙 생성 후 마지막 쓰러짐 규칙에서 실패
    with pytest.raises(KeyError, match="hold_ms"):
        engine.update_config(broken, T0 + 2000)
    assert engine.active_count() == 1

    # 8은 처음 진입한 2000ms부터 500ms를 채우고 9는 쿨다운이 유지된다.
    (other,) = process(engine, 2500, (7, 8, 9))["events"]
    assert (other["track_id"], other["entered_at"]) == (8, T0 + 2000)
    for ms in range(3000, 7001, 500):
        out = process(engine, ms, (7, 8, 9))
    (update,) = out["events"]
    assert update["state"] == "update" and update["event_id"] == start["event_id"]
    assert update["seq"] == start["seq"] + 1
    assert engine.active_count() == 2


def test_new_polygon_and_common_take_effect_before_first_frame():
    engine = RuleEngine("cam1", config())
    new = config()
    new["common"]["min_conf"] = 0.95
    new["rois"][1]["polygon"] = [[0, 0], [0.2, 0], [0.2, 1], [0, 1]]
    assert engine.update_config(new, T0) == []
    assert process(engine, 0)["objects"][0]["roi_ids"] == ["roi-full"]
    moved = [0.05, 0.2, 0.15, 0.5]
    assert process(engine, 100, bbox=moved)["objects"][0]["roi_ids"] == ["roi-door", "roi-full"]
    assert process(engine, 600, bbox=moved)["events"] == []  # conf 0.9 < 0.95
    lowered = dict(new, common=config()["common"])
    assert engine.update_config(lowered, T0 + 600) == []
    assert process(engine, 700, bbox=moved)["events"] == []
    (start,) = process(engine, 1200, bbox=moved)["events"]
    assert start["type"] == "intrusion" and start["roi_id"] == "roi-door"
