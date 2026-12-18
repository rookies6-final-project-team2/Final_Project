"""mqtt_messages.py 단위 테스트: 만든 메시지가 docs/interface/samples와 같은지 확인한다.

실행: engine/ 폴더에서 `python -m pytest tests/test_mqtt_messages.py -q`
"""
import copy
import json
from pathlib import Path

import pytest

from app.mqtt_messages import (
    EVENT_KEYS,
    build_detections,
    build_event,
    build_status,
    offline_payload,
    snapshot_ref,
    to_payload,
    topic,
)

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples"

# 엔진 발행부가 붙이는 필드 (rule_module.md 2.2). 규칙 모듈 출력에는 없음
PUBLISHER_KEYS = ("schema_version", "config_source", "config_version", "snapshot", "frame_objects")


def sample(name):
    return json.loads((SAMPLES / name).read_text(encoding="utf-8"))


def rule_output(sample_event):
    """samples의 events 메시지에서 발행부가 붙이는 필드를 빼 규칙 모듈 출력 형태로 만든다."""
    return {k: v for k, v in sample_event.items() if k not in PUBLISHER_KEYS}


def assert_same_as_sample(message, expected):
    """값이 같고, 키 순서도 samples와 같은지(사람이 비교하기 쉽게) 확인한다."""
    assert message == expected
    assert list(message) == list(expected)
    # JSON으로 보냈다가 받아도 그대로인지 (backend가 받는 모양)
    assert json.loads(to_payload(message)) == expected


def test_topic():
    assert topic("cam1", "detections") == "cctv/cam1/detections"
    assert topic("cam2", "status") == "cctv/cam2/status"


def test_detections_matches_sample():
    s = sample("detections.json")
    msg = build_detections(
        camera_id=s["camera_id"], engine_run_id=s["engine_run_id"], frame_seq=s["frame_seq"],
        ts=s["ts"], ts_source=s["ts_source"], recv_ts=s["recv_ts"], infer_ms=s["infer_ms"],
        width=s["width"], height=s["height"], model=s["model"], objects=s["objects"],
    )
    assert_same_as_sample(msg, s)


def test_detections_empty_objects():
    s = sample("detections.json")
    msg = build_detections(
        camera_id="cam1", engine_run_id=s["engine_run_id"], frame_seq=0, ts=s["ts"],
        ts_source="recv", recv_ts=s["ts"], infer_ms=None, width=1280, height=720,
        model=s["model"], objects=[],
    )
    assert msg["objects"] == []
    assert msg["infer_ms"] is None  # 값이 없으면 키를 빼지 않고 null


def test_detections_rounding():
    s = sample("detections.json")
    obj = {"track_id": None, "class": "person", "conf": 0.912345, "bbox": [0.412345, 0.30114, 0.49875, 0.88204]}
    msg = build_detections(
        camera_id="cam1", engine_run_id=s["engine_run_id"], frame_seq=1, ts=s["ts"],
        ts_source="ntp", recv_ts=s["recv_ts"], infer_ms=18.4321, width=1280, height=720,
        model=s["model"], objects=[obj],
    )
    assert msg["infer_ms"] == 18.4
    assert msg["objects"][0] == {
        "track_id": None, "class": "person", "conf": 0.912,
        "bbox": [0.4123, 0.3011, 0.4988, 0.882], "roi_ids": [],
    }


@pytest.mark.parametrize(
    "name",
    ["event_start.json", "event_loitering_start.json", "event_fall_start.json"],
)
def test_start_event_matches_sample(name):
    s = sample(name)
    msg = build_event(
        rule_output(s), config_source=s["config_source"], config_version=s["config_version"],
        snapshot=snapshot_ref(s["camera_id"], s["event_id"], s["started_at"]),
        frame_objects=s["frame_objects"],
    )
    assert_same_as_sample(msg, s)


@pytest.mark.parametrize("name", ["event_update.json", "event_end.json"])
def test_non_start_event_matches_sample(name):
    s = sample(name)
    msg = build_event(rule_output(s), config_source=s["config_source"], config_version=s["config_version"])
    assert_same_as_sample(msg, s)


def test_snapshot_and_frame_objects_only_on_start():
    s = sample("event_end.json")
    msg = build_event(
        rule_output(s), config_source="file", config_version=1,
        snapshot={"ts": 1, "path": "x.jpg"}, frame_objects=[{"conf": 0.9, "bbox": [0, 0, 1, 1]}],
    )
    assert msg["snapshot"] is None
    assert msg["frame_objects"] is None


def test_start_without_snapshot_dir_is_null():
    # SNAPSHOT_DIR이 없으면 snapshot은 null (규격서 3.2)
    s = sample("event_start.json")
    msg = build_event(rule_output(s), config_source="file", config_version=1, frame_objects=s["frame_objects"])
    assert msg["snapshot"] is None
    assert msg["frame_objects"] == s["frame_objects"]


def test_event_input_is_not_changed():
    event = rule_output(sample("event_start.json"))
    before = copy.deepcopy(event)
    msg = build_event(event, config_source="file", config_version=1)
    msg["rule"]["min_ms"] = 0
    msg["bbox"][0] = 0
    assert event == before


def test_event_missing_key_raises():
    event = rule_output(sample("event_start.json"))
    del event["duration_ms"]
    with pytest.raises(KeyError, match="duration_ms"):
        build_event(event, config_source="file", config_version=1)


def test_event_keys_cover_sample():
    # 규격서가 바뀌어 samples에 키가 추가되면 이 테스트가 먼저 깨지게 함
    s = sample("event_start.json")
    assert set(EVENT_KEYS) | set(PUBLISHER_KEYS) == set(s)


def test_status_online_matches_sample():
    s = sample("status_online.json")
    msg = build_status(**{k: v for k, v in s.items() if k != "schema_version"})
    assert_same_as_sample(msg, s)


def test_offline_payload_matches_sample():
    assert_same_as_sample(offline_payload("cam1"), sample("status_offline.json"))


def test_offline_payload_uses_camera_id():
    assert offline_payload("cam2")["camera_id"] == "cam2"


def test_payload_rejects_nan():
    s = sample("status_online.json")
    msg = build_status(**{k: v for k, v in s.items() if k != "schema_version"} | {"fps_in": float("nan")})
    with pytest.raises(ValueError):
        to_payload(msg)
