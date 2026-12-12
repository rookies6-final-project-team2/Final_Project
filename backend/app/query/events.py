"""E-01 이벤트 목록 조회 (API 설계서 v0.7 보완 2.3·7.1, DB 설계서 v0.7 보완 4장 인덱스).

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

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import BigInteger, Text, Uuid, and_, false, func, literal, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.models import Camera, Dispatch, Event
from app.ingest.events import review_status_of

E = Event.__table__
C = Camera.__table__
D = Dispatch.__table__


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

