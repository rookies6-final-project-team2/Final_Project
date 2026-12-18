"""MQTT 메시지 검증 (MQTT 메시지 규격서 v0.9 보완 1장·3장·4.3).

- 모르는 필드는 무시한다(1.5).
- 열거값(type·state·end_reason·ts_source·status.state)은 문자열로 받아 모르는 값도 통과시킨다.
  저장은 하되 경고 로그를 남기고 후속 처리를 건너뛴다(1.4, 4.3).
- schema_version의 major가 다르면 버린다(4.3).
- 저장·처리에 쓰는 필드만 필수로 둔다. 저장하지 않는 필드(infer_ms, model, duration_ms 등)가
  빠졌다고 메시지 전체를 버리지 않기 위함이다.
"""

import json
import logging
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

log = logging.getLogger(__name__)

SUPPORTED_MAJOR = "1"

KNOWN_EVENT_TYPES = {"intrusion", "loitering", "leaving", "fall"}
KNOWN_EVENT_STATES = {"start", "update", "end"}
KNOWN_END_REASONS = {
    "condition_cleared",
    "track_lost",
    "schedule_ended",
    "config_changed",
    "engine_stop",
    "instant",
    "engine_offline",
}
KNOWN_TS_SOURCES = {"ntp", "recv"}
KNOWN_CAMERA_STATES = {"online", "reconnecting", "offline"}


class InvalidMessage(Exception):
    """버려야 하는 메시지. 사유는 로그로 남긴다."""


class _Message(BaseModel):
    model_config = ConfigDict(extra="ignore")

    schema_version: str
    camera_id: str


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="ignore")

    ts: int
    path: str


class DetectionsMessage(_Message):
    """3.1 cctv/{camera_id}/detections"""

    engine_run_id: uuid.UUID
    frame_seq: int
    ts: int
    ts_source: str
    recv_ts: int
    width: int
    height: int
    # objects[]는 해석하지 않고 JSON으로 통째 저장한다(DB 2.2)
    objects: list[Any]


class EventMessage(_Message):
    """3.2 cctv/{camera_id}/events"""

    event_id: uuid.UUID
    seq: int = Field(ge=0)
    type: str
    state: str
    roi_id: str
    track_id: int
    entered_at: int
    started_at: int
    ts: int
    ended_at: int | None = None
    end_reason: str | None = None
    bbox: list[float] | None = None
    # rule은 해석하지 않고 통째 저장한다(3.2, D5)
    rule: dict[str, Any]
    snapshot: Snapshot | None = None
    frame_objects: list[Any] | None = None


class StatusMessage(_Message):
    """3.3 cctv/{camera_id}/status. LWT(offline)는 schema_version·camera_id·state 외 모두 null."""

    state: str
    ts: int | None = None
    last_frame_ts: int | None = None
    fps_in: float | None = None
    fps_infer: float | None = None
    delay_ms_avg: float | None = None
    infer_ms_avg: float | None = None
    active_events: int | None = None
    config_source: str | None = None
    config_version: int | None = None
    engine_version: str | None = None
    model: str | None = None
    last_error: str | None = None


MODELS: dict[str, type[_Message]] = {
    "detections": DetectionsMessage,
    "events": EventMessage,
    "status": StatusMessage,
}


def parse(kind: str, payload: bytes) -> _Message:
    """payload를 kind(detections·events·status)에 맞게 검증한다. 버릴 메시지면 InvalidMessage."""
    try:
        data = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise InvalidMessage(f"JSON이 아님: {e}") from e
    if not isinstance(data, dict):
        raise InvalidMessage("JSON 객체가 아님")

    version = data.get("schema_version")
    if not isinstance(version, str) or version.split(".")[0] != SUPPORTED_MAJOR:
        raise InvalidMessage(f"지원하지 않는 schema_version: {version!r}")

    try:
        return MODELS[kind].model_validate(data)
    except ValidationError as e:
        raise InvalidMessage(f"필드 오류: {e.errors(include_url=False)}") from e


def unknown_enums(msg: _Message) -> list[str]:
    """모르는 열거값 목록 (로그용). 저장은 그대로 한다."""
    found: list[str] = []

    def check(name: str, value: str | None, known: set[str]) -> None:
        if value is not None and value not in known:
            found.append(f"{name}={value!r}")

    if isinstance(msg, EventMessage):
        check("type", msg.type, KNOWN_EVENT_TYPES)
        check("state", msg.state, KNOWN_EVENT_STATES)
        check("end_reason", msg.end_reason, KNOWN_END_REASONS)
    elif isinstance(msg, DetectionsMessage):
        check("ts_source", msg.ts_source, KNOWN_TS_SOURCES)
    elif isinstance(msg, StatusMessage):
        check("state", msg.state, KNOWN_CAMERA_STATES)
    return found
