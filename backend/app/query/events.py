"""E-01 이벤트 목록·E-02 이벤트 상세 조회 (API 설계서 v0.7 보완 2.3·7.1·7.2, DB 설계서 v0.7 보완 4장 인덱스).

필터 → 정렬 → 커서(키셋)로 나눈다. OFFSET을 쓰지 않고, 정렬마다 DB 설계서 4장의 인덱스를 쓴다.

| 정렬 | ORDER BY | 인덱스 |
|---|---|---|
| desc | started_at DESC, event_id DESC | (started_at, event_id) 또는 (camera_id, started_at, event_id) |
| asc | started_at ASC, event_id ASC | 위와 같음 |
| priority | priority DESC, started_at DESC, event_id DESC | (priority, started_at, event_id) |
| updated (updated_since가 있을 때) | updated_at ASC, event_id ASC | (updated_at, event_id) |

priority는 문자열 'NORMAL' > 'LOW'라 DESC가 곧 NORMAL 먼저다(API 7.1). 값이 늘면 다시 본다.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import BigInteger, Text, Uuid, and_, false, func, literal, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.models import Camera, Dispatch, Event, Operator
from app.ingest.events import review_status_of

E = Event.__table__
C = Camera.__table__
D = Dispatch.__table__
# E-02 표시용 이름 (reviewed_by·assignee 는 user_id)
REVIEWER = Operator.__table__.alias("reviewer")
ASSIGNEE = Operator.__table__.alias("assignee")


@dataclass
class EventFilters:
    camera_ids: list[str] = field(default_factory=list)
    types: list[str] = field(default_factory=list)
    states: list[str] = field(default_factory=list)  # open, closed
    review_statuses: list[str] = field(default_factory=list)
    priorities: list[str] = field(default_factory=list)
    clip_statuses: list[str] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)  # PERSON, FALSE_POSITIVE, none
    from_ms: int | None = None
    to_ms: int | None = None
    updated_since: int | None = None


@dataclass(frozen=True)
class SortSpec:
    name: str
    columns: tuple  # 정렬 컬럼 (event_id 제외)
    descending: bool

    @property
    def key_types(self) -> tuple[type, ...]:
        return tuple(str if c.name == "priority" else int for c in self.columns)


SORTS = {
    "desc": SortSpec("desc", (E.c.started_at,), True),
    "asc": SortSpec("asc", (E.c.started_at,), False),
    "priority": SortSpec("priority", (E.c.priority, E.c.started_at), True),
    "updated": SortSpec("updated", (E.c.updated_at,), False),
}


def _review_condition(status: str):
    if status == "WAITING":
        return and_(E.c.reviewed_at.is_(None), E.c.dispatch_id.is_(None))
    if status == "REJECTED":
        return and_(E.c.reviewed_at.is_not(None), E.c.dispatch_id.is_(None))
    if status == "DISPATCHED":
        return E.c.dispatch_id.is_not(None)
    raise ValueError(status)


def where_clauses(f: EventFilters) -> list:
    """같은 키 반복은 OR, 다른 키끼리는 AND (API 2.3)."""
    w = []
    if f.camera_ids:
        w.append(E.c.camera_id.in_(f.camera_ids))
    if f.types:
        w.append(E.c.type.in_(f.types))
    if f.states:
        conds = []
        if "open" in f.states:
            conds.append(E.c.ended_at.is_(None))
        if "closed" in f.states:
            conds.append(E.c.ended_at.is_not(None))
        w.append(or_(*conds))
    if f.review_statuses:
        w.append(or_(*[_review_condition(s) for s in dict.fromkeys(f.review_statuses)]))
    if f.priorities:
        w.append(E.c.priority.in_(f.priorities))
    if f.clip_statuses:
        w.append(E.c.clip_status.in_(f.clip_statuses))
    if f.labels:
        values = [v for v in f.labels if v != "none"]
        conds = []
        if values:
            conds.append(E.c.operator_label.in_(values))
        if "none" in f.labels:
            conds.append(E.c.operator_label.is_(None))
        w.append(or_(*conds) if conds else false())
    if f.from_ms is not None:
        w.append(E.c.started_at >= f.from_ms)
    if f.to_ms is not None:
        w.append(E.c.started_at <= f.to_ms)
    if f.updated_since is not None:
        w.append(E.c.updated_at >= f.updated_since)
    return w


def _keyset(sort: SortSpec, after: list[Any]):
    """커서 다음 행 조건. (정렬값..., event_id) 행 비교라 인덱스 범위 검색이 된다."""
    cols = [*sort.columns, E.c.event_id]
    params = []
    for col, value in zip(cols, after):
        if col is E.c.event_id:
            params.append(literal(value, Uuid()))
        elif col is E.c.priority:
            params.append(literal(value, Text()))
        else:
            params.append(literal(value, BigInteger()))
    left, right = tuple_(*cols), tuple_(*params)
    return left < right if sort.descending else left > right


def _order_by(sort: SortSpec) -> list:
    cols = [*sort.columns, E.c.event_id]
    return [c.desc() if sort.descending else c.asc() for c in cols]


def _cursor_keys(sort: SortSpec, row) -> list[Any]:
    return [*(row._mapping[c.name] for c in sort.columns), str(row.event_id)]


def _to_item(row) -> dict[str, Any]:
    clip_summary = row.clip_summary
    summary = clip_summary if clip_summary is not None else row.quick_summary
    dispatch_needed = row.dispatch_needed if isinstance(row.dispatch_needed, bool) else None
    return {
        "event_id": str(row.event_id),
        "camera_id": row.camera_id,
        "camera_name": row.camera_name,
        "type": row.type,
        "roi_id": row.roi_id,
        "track_id": row.track_id,
        "state": row.state,
        "started_at": row.started_at,
        "ended_at": row.ended_at,
        "updated_at": row.updated_at,
        "priority": row.priority,
        "quick_status": row.quick_status,
        "clip_status": row.clip_status,
        "review_status": review_status_of(row.reviewed_at, row.dispatch_id),
        "reviewed_at": row.reviewed_at,
        "dispatch_id": row.dispatch_id,
        "dispatch_status": row.dispatch_status,
        "dispatch_needed": dispatch_needed,
        "operator_label": row.operator_label,
        "summary": summary,
    }


def build_list_query(f: EventFilters, sort: SortSpec, after: list[Any] | None, limit: int):
    # rule·vlm_input 같은 큰 JSONB는 읽지 않는다. 요약·출동 권고만 JSON에서 꺼낸다.
    # clip_result가 배열(재판단)이면 ->>가 null이라 1차에서는 dict만 반영된다(재판단 기본 꺼짐).
    stmt = (
        select(
            E.c.event_id,
            E.c.camera_id,
            C.c.name.label("camera_name"),
            E.c.type,
            E.c.roi_id,
            E.c.track_id,
            E.c.state,
            E.c.started_at,
            E.c.ended_at,
            E.c.updated_at,
            E.c.priority,
            E.c.quick_status,
            E.c.clip_status,
            E.c.reviewed_at,
            E.c.dispatch_id,
            D.c.dispatch_status,
            E.c.operator_label,
            E.c.quick_result["summary"].astext.label("quick_summary"),
            E.c.clip_result["summary"].astext.label("clip_summary"),
            E.c.clip_result["dispatch_needed"].label("dispatch_needed"),
        )
        .select_from(
            E.join(C, C.c.camera_id == E.c.camera_id).outerjoin(D, D.c.dispatch_id == E.c.dispatch_id)
        )
        .where(*where_clauses(f))
        .order_by(*_order_by(sort))
        .limit(limit)
    )
    if after is not None:
        stmt = stmt.where(_keyset(sort, after))
    return stmt


async def list_events(
    conn: AsyncConnection,
    f: EventFilters,
    sort: SortSpec,
    after: list[Any] | None,
    size: int,
    include_total: bool,
) -> tuple[list[dict[str, Any]], list[Any] | None, int | None]:
    """(items, 다음 커서 키 또는 None, total_count 또는 None)."""
    rows = list(await conn.execute(build_list_query(f, sort, after, size + 1)))
    next_keys = None
    if len(rows) > size:
        rows = rows[:size]
        next_keys = _cursor_keys(sort, rows[-1])
    total = None
    if include_total:
        count = select(func.count()).select_from(E).where(*where_clauses(f))
        total = (await conn.execute(count)).scalar_one()
    return [_to_item(r) for r in rows], next_keys, total



# ---------- E-02 이벤트 상세 (API 설계서 7.2) ----------

CLIP_ASSESSMENT_TYPES = ("loitering", "fall")


def _clip_assessment(row) -> dict[str, Any] | None:
    """배회·쓰러짐만 객체. 1차는 clip_result가 dict(재판단 꺼짐)이고 DONE일 때만 last_success를 채운다."""
    if row.type not in CLIP_ASSESSMENT_TYPES:
        return None
    status = row.clip_status or "PENDING"
    result = row.clip_result
    last_success = result if isinstance(result, dict) and status == "DONE" else None
    return {"status": status, "attempt": 1, "last_success": last_success}


def _to_detail(row, event_ids: list[str]) -> dict[str, Any]:
    quick = row.quick_result if isinstance(row.quick_result, dict) else {}
    clip_assessment = _clip_assessment(row)
    success = clip_assessment["last_success"] if clip_assessment else None
    if success is not None:
        suspected = bool(success.get("is_false_positive"))
    else:
        suspected = row.quick_status == "NOT_PERSON"

    dispatch = None
    if row.dispatch_id is not None:
        dispatch = {
            "dispatch_id": row.dispatch_id,
            "status": row.dispatch_status,
            "event_ids": event_ids,
            "assignee": row.assigned_responder_id,  # 배치 전에는 null
            "assignee_name": row.assignee_name,
            "assigned_at": row.assigned_at,
            "sent_at": row.sent_at,
            "completed_at": row.completed_at,
            "appearance_status": row.appearance_status,
        }

    operator_label = None
    if row.operator_label is not None:
        operator_label = {
            "label": row.operator_label,
            "false_positive_type": row.false_positive_type,
            "memo": row.label_memo,
            "labeled_by": row.labeled_by,
            "labeled_at": row.labeled_at,
        }

    return {
        "event_id": str(row.event_id),
        "camera_id": row.camera_id,
        "camera_name": row.camera_name,
        "is_ir": row.is_ir,
        "stream_path": row.stream_path,  # 녹화 조회용. 응답에는 넣지 않음
        "track_id": row.track_id,
        "roi_id": row.roi_id,
        "type": row.type,
        "state": row.state,
        "rule": row.rule,
        "entered_at": row.entered_at,
        "started_at": row.started_at,
        "ended_at": row.ended_at,
        "end_reason": row.end_reason,
        "updated_at": row.updated_at,
        "priority": row.priority,
        "quick": {
            "status": row.quick_status,
            "summary": quick.get("summary"),
            "confidence": quick.get("confidence"),
        },
        "appearance": row.appearance,
        "clip": None,  # DB 연결을 반환한 뒤 API에서 Playback을 조회해 채움
        "snapshot": None,  # 엔진 1차가 snapshot을 저장하지 않음
        "clip_assessment": clip_assessment,
        "suspected_false_positive": suspected,
        "review": {
            "status": review_status_of(row.reviewed_at, row.dispatch_id),
            "reviewed_by": row.reviewed_by,
            "reviewed_by_name": row.reviewed_by_name,
            "reviewed_at": row.reviewed_at,
        },
        "dispatch": dispatch,
        "operator_label": operator_label,
    }


async def get_event_detail(conn: AsyncConnection, event_id: uuid.UUID) -> dict[str, Any] | None:
    """E-02 응답 dict와 내부용 stream_path. 이벤트가 없으면 None."""
    stmt = (
        select(
            E.c.event_id,
            E.c.camera_id,
            C.c.name.label("camera_name"),
            C.c.is_ir,
            C.c.stream_path,
            E.c.track_id,
            E.c.roi_id,
            E.c.type,
            E.c.state,
            E.c.rule,
            E.c.entered_at,
            E.c.started_at,
            E.c.ended_at,
            E.c.end_reason,
            E.c.updated_at,
            E.c.priority,
            E.c.quick_status,
            E.c.quick_result,
            E.c.appearance,
            E.c.clip_status,
            E.c.clip_result,
            E.c.reviewed_by,
            REVIEWER.c.name.label("reviewed_by_name"),
            E.c.reviewed_at,
            E.c.dispatch_id,
            D.c.dispatch_status,
            D.c.assigned_responder_id,
            ASSIGNEE.c.name.label("assignee_name"),
            D.c.assigned_at,
            D.c.sent_at,
            D.c.completed_at,
            D.c.appearance_status,
            E.c.operator_label,
            E.c.false_positive_type,
            E.c.label_memo,
            E.c.labeled_by,
            E.c.labeled_at,
        )
        .select_from(
            E.outerjoin(C, C.c.camera_id == E.c.camera_id)
            .outerjoin(D, D.c.dispatch_id == E.c.dispatch_id)
            .outerjoin(REVIEWER, REVIEWER.c.user_id == E.c.reviewed_by)
            .outerjoin(ASSIGNEE, ASSIGNEE.c.user_id == D.c.assigned_responder_id)
        )
        .where(E.c.event_id == event_id)
    )
    row = (await conn.execute(stmt)).first()
    if row is None:
        return None
    event_ids: list[str] = []
    if row.dispatch_id is not None:
        ids = await conn.execute(
            select(E.c.event_id).where(E.c.dispatch_id == row.dispatch_id).order_by(E.c.event_id)
        )
        event_ids = [str(i) for i in ids.scalars()]
    return _to_detail(row, event_ids)
