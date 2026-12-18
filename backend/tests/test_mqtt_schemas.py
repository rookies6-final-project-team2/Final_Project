"""MQTT 메시지 검증 테스트 (DB 불필요). 기준: MQTT 메시지 규격서 v0.9 보완 1.4·1.5·4.3."""

import json
from pathlib import Path

import pytest

from app.mqtt.schemas import (
    DetectionsMessage,
    EventMessage,
    InvalidMessage,
    StatusMessage,
    parse,
    unknown_enums,
)

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples"


def raw(name: str) -> dict:
    return json.loads((SAMPLES / name).read_text(encoding="utf-8"))


def dumps(d: dict) -> bytes:
    return json.dumps(d).encode()


@pytest.mark.parametrize(
    ("kind", "name", "model"),
    [
        ("detections", "detections.json", DetectionsMessage),
        ("events", "event_start.json", EventMessage),
        ("events", "event_update.json", EventMessage),
        ("events", "event_end.json", EventMessage),
        ("events", "event_loitering_start.json", EventMessage),
        ("events", "event_fall_start.json", EventMessage),
        ("status", "status_online.json", StatusMessage),
        ("status", "status_offline.json", StatusMessage),
    ],
)
def test_samples_parse(kind, name, model):
    msg = parse(kind, (SAMPLES / name).read_bytes())
    assert isinstance(msg, model)
    assert unknown_enums(msg) == []


def test_unknown_field_is_ignored():
    d = raw("event_start.json") | {"new_field": 1}
    msg = parse("events", dumps(d))
    assert not hasattr(msg, "new_field")


def test_minor_version_is_accepted():
    d = raw("event_start.json") | {"schema_version": "1.3"}
    assert parse("events", dumps(d)).schema_version == "1.3"


@pytest.mark.parametrize("version", ["2.0", "0.9", None, 1, ""])
def test_other_major_is_dropped(version):
    d = raw("event_start.json") | {"schema_version": version}
    with pytest.raises(InvalidMessage):
        parse("events", dumps(d))


@pytest.mark.parametrize("payload", [b"not json", b"[1, 2]", b"\xff\xfe"])
def test_broken_payload_is_dropped(payload):
    with pytest.raises(InvalidMessage):
        parse("events", payload)


def test_missing_required_field_is_dropped():
    d = raw("event_start.json")
    del d["event_id"]
    with pytest.raises(InvalidMessage):
        parse("events", dumps(d))


def test_unknown_enum_values_pass_and_are_reported():
    d = raw("event_end.json") | {"type": "crowd", "end_reason": "new_reason"}
    msg = parse("events", dumps(d))
    assert msg.type == "crowd"
    assert unknown_enums(msg) == ["type='crowd'", "end_reason='new_reason'"]


def test_lwt_status_has_only_three_fields():
    msg = parse("status", (SAMPLES / "status_offline.json").read_bytes())
    assert msg.state == "offline"
    assert msg.ts is None
