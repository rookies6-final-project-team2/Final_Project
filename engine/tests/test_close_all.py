"""RuleEngine.close_all · active_count 단위 테스트 (엔진 정상 종료 engine_stop).

기준: rule_module.md 2장 close_all(ts, reason="engine_stop"), MQTT 규격서 3.2 시각 필드(engine_stop의 ended_at = 이 메시지의 ts) · 4.2.
실행: engine/ 폴더에서 `python -m pytest tests/test_close_all.py -q`
"""
import copy
import json
from pathlib import Path

from app.rules import RuleEngine

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples"
ROI_CONFIG = json.loads((SAMPLES / "roi_cam1.json").read_text(encoding="utf-8"))

T0 = 1795445016123  # 2026-11-23 월요일 23:43:36 KST, 침입 시간대 안
STEP = 100
INSIDE_BBOX = [0.4123, 0.3011, 0.4987, 0.882]  # 기준점이 roi-store 안
OTHER_INSIDE_BBOX = [0.5, 0.3011, 0.58, 0.8]  # 기준점이 roi-store 안 (다른 사람)


def obj(bbox=INSIDE_BBOX, track_id=7, conf=0.912):
    return {"track_id": track_id, "class": "person", "conf": conf, "bbox": list(bbox)}


def run(engine, start, end, objects, ts_source="ntp"):
    """start~end(포함)를 STEP 간격으로 처리하고 이벤트를 모아 돌려준다."""
    events = []
    for seq, ts in enumerate(range(start, end + 1, STEP)):
        out = engine.process({
            "frame_seq": seq, "ts": ts, "ts_source": ts_source,
            "width": 1280, "height": 720, "objects": objects,
        })
        events.extend(out["events"])
    return events


def make_engine():
    return RuleEngine("cam1", copy.deepcopy(ROI_CONFIG))


def test_close_all_ends_active_event_with_engine_stop():
    engine = make_engine()
    events = run(engine, T0, T0 + 3000, [obj(track_id=7, conf=0.9)])
    start = [e for e in events if e["state"] == "start"]
    assert len(start) == 1 and start[0]["type"] == "intrusion"
    assert engine.active_count() == 1

    last_ts = T0 + 3000  # 마지막으로 처리한 프레임
    ended = engine.close_all(last_ts)
    assert len(ended) == 1
    end = ended[0]
    assert end["event_id"] == start[0]["event_id"]
    assert end["state"] == "end"
    assert end["seq"] == 1  # start 뒤 update 없이 (5초 전) 바로 end
    assert end["end_reason"] == "engine_stop"
    assert end["ts"] == last_ts and end["ended_at"] == last_ts
    assert end["ts_source"] == "ntp"  # 마지막으로 판정한 프레임의 값
    assert end["duration_ms"] == last_ts - start[0]["entered_at"]
    assert end["bbox"] == INSIDE_BBOX and end["conf"] == 0.9
    assert engine.active_count() == 0
    assert engine.close_all(last_ts) == []  # 다시 불러도 낼 것이 없음


def test_close_all_without_active_events_returns_empty():
    engine = make_engine()
    assert engine.close_all(T0) == []
    run(engine, T0, T0 + 500, [obj()])  # min_ms(1000) 전: 후보만 있음
    assert engine.active_count() == 0
    assert engine.close_all(T0 + 500) == []


def test_close_all_orders_by_track_and_uses_given_ts_source():
    engine = make_engine()
    run(engine, T0, T0 + 2000, [obj(OTHER_INSIDE_BBOX, track_id=9), obj(track_id=3)])
    assert engine.active_count() == 2
    ended = engine.close_all(T0 + 2000, ts_source="recv")
    assert [e["track_id"] for e in ended] == [3, 9]
    assert {e["ts_source"] for e in ended} == {"recv"}
    assert {e["end_reason"] for e in ended} == {"engine_stop"}


def test_active_count_follows_start_and_end():
    """active_count = 각 규칙 state_counts()["active"] 합 (status.active_events)."""
    engine = make_engine()
    run(engine, T0, T0 + 2000, [obj(OTHER_INSIDE_BBOX, track_id=9), obj(track_id=3)])
    assert engine.active_count() == 2
    # track 9 만 계속 보이고 track 3 은 사라짐 → track_lost_ms(1500) 뒤 track 3 만 end
    events = run(engine, T0 + 2100, T0 + 4000, [obj(OTHER_INSIDE_BBOX, track_id=9)])
    assert [(e["track_id"], e["end_reason"]) for e in events if e["state"] == "end"] == [(3, "track_lost")]
    assert engine.active_count() == 1
