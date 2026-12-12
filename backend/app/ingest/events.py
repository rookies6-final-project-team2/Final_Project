"""events 저장 (MQTT 규격서 4.3, DB 설계서 v0.7 보완 2.5·4장).

한 문장 upsert로 (event_id, seq) 중복 제거와 순서 뒤바뀜을 처리한다.
- 처음 보는 event_id면 state와 상관없이 이벤트를 만든다(start 유실 대비).
- 이미 있으면 last_seq보다 큰 seq만 반영한다. 같은 seq·작은 seq는 무시.
- 이미 end인 이벤트에는 end만 반영하고 start·update는 무시한다.
  engine_offline으로 닫은 뒤 엔진의 실제 end가 오면 ended_at·end_reason을 엔진 값으로 덮어쓴다.
- 동시에 같은 event_id가 들어와도 DB가 행 잠금으로 순서를 정한다.
"""

import enum
import logging
import time
from dataclasses import dataclass

from sqlalchemy import or_, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.models import Event
from app.mqtt.schemas import EventMessage

log = logging.getLogger(__name__)

# 구간 판정 대상(DB 2.5 clip_status, API 10.2). 나머지 type은 clip_status null
CLIP_TYPES = {"loitering", "fall"}


class SaveResult(enum.Enum):
    CREATED = "created"
    UPDATED = "updated"
    IGNORED = "ignored"  # 중복·이전 seq·종료 뒤 start/update


@dataclass(frozen=True)
class EventSaved:
    """저장(커밋) 직후 알림 훅(3.15 SSE event.created·event.updated)에 넘기는 값.

    훅에서 DB를 다시 읽지 않도록 SSE data에 필요한 값을 저장 문장의 RETURNING으로 받아 둔다.
    """

    event_id: str
    camera_id: str
    result: SaveResult
    updated_at: int
    type: str
    track_id: int
    started_at: int
    priority: str
    review_status: str


def review_status_of(reviewed_at: int | None, dispatch_id: str | None) -> str:
    """API 설계서 2.4 ReviewStatus. reviewed_at·dispatch_id로 계산한다."""
    if dispatch_id is not None:
        return "DISPATCHED"
    if reviewed_at is not None:
        return "REJECTED"
    return "WAITING"


# 저장 직후 알림에 쓰는 컬럼 (RETURNING)
_NOTIFY_COLUMNS = (
    Event.event_id,
    Event.camera_id,
    Event.updated_at,
    Event.type,
    Event.track_id,
    Event.started_at,
    Event.priority,
    Event.reviewed_at,
    Event.dispatch_id,
)


def _to_saved(row, result: SaveResult) -> EventSaved:
    return EventSaved(
        event_id=str(row.event_id),
        camera_id=row.camera_id,
        result=result,
        updated_at=row.updated_at,
        type=row.type,
        track_id=row.track_id,
        started_at=row.started_at,
        priority=row.priority,
        review_status=review_status_of(row.reviewed_at, row.dispatch_id),
    )


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def _create_values(msg: EventMessage, now: int) -> dict:
    is_start = msg.state == "start"
    vlm_input = None
    if is_start:
        # 근거 프레임 참조·대상 박스·근거 프레임의 objects (DB 2.5 vlm_input, 12/10)
        vlm_input = {
            "snapshot": msg.snapshot.model_dump() if msg.snapshot else None,
            "bbox": msg.bbox,
            "frame_objects": msg.frame_objects,
        }
    return {
        "event_id": msg.event_id,
        "camera_id": msg.camera_id,
        "track_id": msg.track_id,
        "roi_id": msg.roi_id,
        "type": msg.type,
        "state": msg.state,
        "last_seq": msg.seq,
        "entered_at": msg.entered_at,
        "started_at": msg.started_at,
        "last_event_ts": msg.ts,
        "ended_at": msg.ended_at,
        "end_reason": msg.end_reason,
        "rule": msg.rule,
        "vlm_input": vlm_input,
        # start가 없거나 근거 프레임이 없으면 즉시 판정 생략(DB 4장)
        "quick_status": "PENDING" if is_start and msg.snapshot else "SKIPPED",
        "clip_status": "PENDING" if msg.type in CLIP_TYPES else None,
        "updated_at": now,
    }


async def upsert_event(
    conn: AsyncConnection, msg: EventMessage, now: int | None = None
) -> tuple[SaveResult, EventSaved | None]:
    """events 메시지 1건을 반영한다. 호출한 쪽이 트랜잭션을 커밋한다.

    반영했으면 (CREATED|UPDATED, 알림 값), 무시했으면 (IGNORED, None)을 돌려준다.
    """
    now = now_ms() if now is None else now
    stmt = insert(Event).values(**_create_values(msg, now))
    excluded = stmt.excluded
    stmt = stmt.on_conflict_do_update(
        index_elements=[Event.event_id],
        set_={
            "state": excluded.state,
            "last_seq": excluded.last_seq,
            "last_event_ts": excluded.last_event_ts,
            "ended_at": excluded.ended_at,
            "end_reason": excluded.end_reason,
            "updated_at": excluded.updated_at,
        },
        where=(Event.last_seq < excluded.last_seq)
        & or_(Event.state != "end", excluded.state == "end"),
    ).returning(*_NOTIFY_COLUMNS, text("(xmax = 0) AS inserted"))
    row = (await conn.execute(stmt)).first()
    if row is None:
        return SaveResult.IGNORED, None
    result = SaveResult.CREATED if row.inserted else SaveResult.UPDATED
    return result, _to_saved(row, result)


async def close_open_events_offline(
    conn: AsyncConnection, camera_id: str, last_detection_ts: int | None, now: int | None = None
) -> list[EventSaved]:
    """엔진 offline: 그 카메라의 진행 중 이벤트를 engine_offline으로 닫는다(MQTT 4.3, DB 4장).

    ended_at = max(카메라별 마지막 수신 detections ts, 이벤트의 last_event_ts).
    detections가 없으면 last_event_ts. last_seq는 그대로 두어 엔진의 실제 end(더 큰 seq)가
    나중에 오면 반영되게 한다. 닫은 이벤트마다 알림 값(UPDATED)을 돌려준다.
    """
    now = now_ms() if now is None else now
    if last_detection_ts is None:
        ended_at = Event.last_event_ts
    else:
        ended_at = text("GREATEST(:det_ts, events.last_event_ts)").bindparams(det_ts=last_detection_ts)
    stmt = (
        update(Event)
        .where(Event.camera_id == camera_id, Event.state != "end")
        .values(state="end", ended_at=ended_at, end_reason="engine_offline", updated_at=now)
        .returning(*_NOTIFY_COLUMNS)
    )
    return [_to_saved(r, SaveResult.UPDATED) for r in await conn.execute(stmt)]
