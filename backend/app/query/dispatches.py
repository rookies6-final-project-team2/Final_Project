"""출동 확정·출동 안 함·요원 배치·완료 DB 처리 (API 설계서 8장, DB 설계서 2.4·3.2).

- 확정(D-01)과 출동 안 함(D-02)은 고른 이벤트 행을 잠그고(FOR UPDATE) 한 트랜잭션에서 전부 저장하거나 전부 저장하지 않는다.
- 배치는 트랜잭션 단위 advisory lock 으로 한 번에 하나씩만 돈다. 같은 요원이 두 출동에 동시에 배치되지 않는다.
- 요원 선택: 미완료(PROCESSING·SENT) 출동이 없는 RESPONDER 중 배치 이력이 없는 요원 → 가장 오래 전에 배치된 요원.
  출동은 확정이 빠른 순(reviewed_at)으로 배치한다. 대기 요원이 없으면 PENDING·assignee null 로 둔다.
- 발송: 푸시(P-01)는 아직 없어 SSE(dispatch.sent)만 보낸다. 실패할 단계가 없어 배치와 같은 트랜잭션에서 SENT·sent_at 을 기록한다.
  푸시를 붙이면 배치 때 PROCESSING, 발송 성공 뒤 SENT 로 나눈다.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select, text, tuple_, update
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.models import Camera, Dispatch, Event, Operator

D = Dispatch.__table__
E = Event.__table__
O = Operator.__table__
C = Camera.__table__
# 응답 표시용 이름 (reviewed_by·assignee 는 user_id)
REVIEWER = O.alias("reviewer")
ASSIGNEE = O.alias("assignee")

# pg_advisory_xact_lock 키 (배치 직렬화용, 다른 용도와 겹치지 않는 임의 값)
ASSIGN_LOCK_KEY = 7_310_001
ACTIVE_STATUSES = ("PROCESSING", "SENT")


class EventsNotFound(Exception):
    def __init__(self, event_ids: list[str]) -> None:
        super().__init__(event_ids)
        self.event_ids = event_ids


class AlreadyDispatched(Exception):
    """D-01: 다른 출동에 속한 이벤트가 섞임. items = [{event_id, dispatch_id}]"""

    def __init__(self, items: list[dict[str, str]]) -> None:
        super().__init__(items)
        self.items = items


class AlreadyReviewed(Exception):
    """D-01: 출동 안 함인 이벤트가 섞임 / D-02: 출동 확정된 이벤트가 섞임. 판단은 한 번만(화면설계서 W-03)."""

    def __init__(self, event_ids: list[str]) -> None:
        super().__init__(event_ids)
        self.event_ids = event_ids


class DispatchNotFound(Exception):
    pass


class NotAssignee(Exception):
    pass


class DispatchNotSent(Exception):
    pass


@dataclass
class EventRef:
    """커밋 뒤 SSE 를 보낼 때 쓰는 이벤트 정보."""

    event_id: str
    camera_id: str
    priority: str


@dataclass
class ConfirmResult:
    created: bool
    dispatch: dict[str, Any]
    events: list[EventRef] = field(default_factory=list)


@dataclass
class RejectResult:
    items: list[dict[str, Any]]
    changed: list[EventRef]


@dataclass
class CompleteResult:
    changed: bool
    dispatch: dict[str, Any]
    events: list[EventRef] = field(default_factory=list)


@dataclass
class AssignedDispatch:
    dispatch: dict[str, Any]
    events: list[EventRef]


# ---------- 공통 조회 ----------


async def _lock_events(conn: AsyncConnection, keys: list[uuid.UUID]):
    """고른 이벤트를 event_id 순으로 잠근다(교착 방지). 없는 event_id 가 있으면 EventsNotFound."""
    stmt = (
        select(
            E.c.event_id, E.c.camera_id, E.c.priority, E.c.dispatch_id, E.c.reviewed_by, E.c.reviewed_at,
            REVIEWER.c.name.label("reviewed_by_name"),
        )
        .select_from(E.outerjoin(REVIEWER, REVIEWER.c.user_id == E.c.reviewed_by))
        .where(E.c.event_id.in_(keys))
        .order_by(E.c.event_id)
        .with_for_update(of=E)
    )
    rows = (await conn.execute(stmt)).all()
    found = {r.event_id for r in rows}
    missing = [str(k) for k in keys if k not in found]
    if missing:
        raise EventsNotFound(missing)
    return rows


async def _event_refs(conn: AsyncConnection, dispatch_id: str) -> list[EventRef]:
    rows = await conn.execute(
        select(E.c.event_id, E.c.camera_id, E.c.priority)
        .where(E.c.dispatch_id == dispatch_id)
        .order_by(E.c.event_id)
    )
    return [EventRef(str(r.event_id), r.camera_id, r.priority) for r in rows]


async def get_dispatch(conn: AsyncConnection, dispatch_id: str) -> dict[str, Any] | None:
    """D-01 응답 형식의 출동. 없으면 None."""
    stmt = (
        select(D, REVIEWER.c.name.label("reviewed_by_name"), ASSIGNEE.c.name.label("assignee_name"))
        .select_from(
            D.outerjoin(REVIEWER, REVIEWER.c.user_id == D.c.reviewed_by).outerjoin(
                ASSIGNEE, ASSIGNEE.c.user_id == D.c.assigned_responder_id
            )
        )
        .where(D.c.dispatch_id == dispatch_id)
    )
    row = (await conn.execute(stmt)).first()
    if row is None:
        return None
    refs = await _event_refs(conn, dispatch_id)
    return {
        "dispatch_id": row.dispatch_id,
        "event_ids": [r.event_id for r in refs],
        "status": row.dispatch_status,
        "reviewed_by": row.reviewed_by,
        "reviewed_by_name": row.reviewed_by_name,
        "reviewed_at": row.reviewed_at,
        "assignee": row.assigned_responder_id,
        "assignee_name": row.assignee_name,
        "assigned_at": row.assigned_at,
        "sent_at": row.sent_at,
        "completed_at": row.completed_at,
        "appearance_status": row.appearance_status,
    }


# ---------- D-01 출동 확정 ----------


async def confirm_dispatch(
    conn: AsyncConnection, keys: list[uuid.UUID], user_id: str, now: int
) -> ConfirmResult:
    rows = await _lock_events(conn, keys)
    dispatched = [r for r in rows if r.dispatch_id is not None]
    if dispatched:
        ids = {r.dispatch_id for r in dispatched}
        if len(dispatched) == len(rows) and len(ids) == 1:
            dispatch_id = ids.pop()
            members = await conn.execute(select(E.c.event_id).where(E.c.dispatch_id == dispatch_id))
            if set(members.scalars()) == set(keys):  # 같은 목록 재시도
                dispatch = await get_dispatch(conn, dispatch_id)
                assert dispatch is not None
                return ConfirmResult(False, dispatch)
        raise AlreadyDispatched([{"event_id": str(r.event_id), "dispatch_id": r.dispatch_id} for r in dispatched])
    rejected = [str(r.event_id) for r in rows if r.reviewed_at is not None]
    if rejected:  # 출동 안 함은 되돌리지 않는다(웹도 판단 완료 후 변경 불가)
        raise AlreadyReviewed(rejected)

    dispatch_id = str(uuid.uuid4())
    await conn.execute(
        D.insert().values(
            dispatch_id=dispatch_id, reviewed_by=user_id, reviewed_at=now, dispatch_status="PENDING", updated_at=now
        )
    )
    await conn.execute(
        update(E)
        .where(E.c.event_id.in_(keys))
        .values(dispatch_id=dispatch_id, reviewed_by=user_id, reviewed_at=now, updated_at=now)
    )
    dispatch = await get_dispatch(conn, dispatch_id)
    assert dispatch is not None
    return ConfirmResult(True, dispatch, [EventRef(str(r.event_id), r.camera_id, r.priority) for r in rows])


# ---------- D-02 출동 안 함 ----------


async def reject_events(
    conn: AsyncConnection, keys: list[uuid.UUID], user_id: str, user_name: str | None, now: int
) -> RejectResult:
    rows = await _lock_events(conn, keys)
    dispatched = [str(r.event_id) for r in rows if r.dispatch_id is not None]
    if dispatched:
        raise AlreadyReviewed(dispatched)
    todo = [r for r in rows if r.reviewed_at is None]
    if todo:
        await conn.execute(
            update(E)
            .where(E.c.event_id.in_([r.event_id for r in todo]))
            .values(reviewed_by=user_id, reviewed_at=now, updated_at=now)
        )
    new_ids = {r.event_id for r in todo}
    by_id = {r.event_id: r for r in rows}
    items = []
    for key in keys:  # 요청 순서
        r = by_id[key]
        changed = key in new_ids
        items.append({
            "event_id": str(key),
            "review_status": "REJECTED",
            "reviewed_by": user_id if changed else r.reviewed_by,
            "reviewed_by_name": user_name if changed else r.reviewed_by_name,
            "reviewed_at": now if changed else r.reviewed_at,
        })
    changed_refs = [EventRef(str(r.event_id), r.camera_id, r.priority) for r in todo]
    return RejectResult(items, changed_refs)


# ---------- 요원 배치 ----------


async def _next_responder(conn: AsyncConnection) -> str | None:
    busy = select(D.c.assigned_responder_id).where(
        D.c.dispatch_status.in_(ACTIVE_STATUSES), D.c.assigned_responder_id.is_not(None)
    )
    last = (
        select(D.c.assigned_responder_id.label("user_id"), func.max(D.c.assigned_at).label("last_assigned_at"))
        .where(D.c.assigned_responder_id.is_not(None))
        .group_by(D.c.assigned_responder_id)
        .subquery()
    )
    stmt = (
        select(O.c.user_id)
        .select_from(O.outerjoin(last, last.c.user_id == O.c.user_id))
        .where(O.c.role == "RESPONDER", O.c.user_id.not_in(busy))
        .order_by(last.c.last_assigned_at.asc().nulls_first(), O.c.user_id)
        .limit(1)
    )
    return (await conn.execute(stmt)).scalar()


async def assign_pending(conn: AsyncConnection, now: int) -> list[AssignedDispatch]:
    """배치 대기(PENDING) 출동을 확정 순서대로 빈 요원에게 배치하고 발송(SENT)으로 둔다."""
    await conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": ASSIGN_LOCK_KEY})
    assigned: list[AssignedDispatch] = []
    while True:
        dispatch_id = (
            await conn.execute(
                select(D.c.dispatch_id)
                .where(D.c.dispatch_status == "PENDING")
                .order_by(D.c.reviewed_at, D.c.dispatch_id)
                .limit(1)
            )
        ).scalar()
        if dispatch_id is None:
            break
        responder = await _next_responder(conn)
        if responder is None:
            break
        await conn.execute(
            update(D)
            .where(D.c.dispatch_id == dispatch_id)
            .values(
                dispatch_status="SENT", assigned_responder_id=responder, assigned_at=now, sent_at=now, updated_at=now
            )
        )
        await conn.execute(update(E).where(E.c.dispatch_id == dispatch_id).values(updated_at=now))
        dispatch = await get_dispatch(conn, dispatch_id)
        assert dispatch is not None
        assigned.append(AssignedDispatch(dispatch, await _event_refs(conn, dispatch_id)))
    return assigned


# ---------- D-04 출동 완료 ----------


async def complete_dispatch(conn: AsyncConnection, dispatch_id: str, user_id: str, now: int) -> CompleteResult:
    row = (
        await conn.execute(select(D).where(D.c.dispatch_id == dispatch_id).with_for_update())
    ).first()
    if row is None:
        raise DispatchNotFound
    if row.assigned_responder_id != user_id:
        raise NotAssignee
    if row.dispatch_status == "COMPLETED":
        dispatch = await get_dispatch(conn, dispatch_id)
        assert dispatch is not None
        return CompleteResult(False, dispatch)
    if row.dispatch_status != "SENT":
        raise DispatchNotSent
    await conn.execute(
        update(D)
        .where(D.c.dispatch_id == dispatch_id)
        .values(dispatch_status="COMPLETED", completed_at=now, updated_at=now)
    )
    await conn.execute(update(E).where(E.c.dispatch_id == dispatch_id).values(updated_at=now))
    dispatch = await get_dispatch(conn, dispatch_id)
    assert dispatch is not None
    return CompleteResult(True, dispatch, await _event_refs(conn, dispatch_id))


# ---------- D-03 본인 출동 목록 ----------


async def list_my_dispatches(
    conn: AsyncConnection,
    user_id: str,
    statuses: list[str],
    after: list[Any] | None,
    size: int,
) -> tuple[list[dict[str, Any]], list[Any] | None]:
    """발송 최신순(sent_at, dispatch_id 내림차순). (항목, 다음 커서 키)"""
    where = [D.c.assigned_responder_id == user_id, D.c.dispatch_status.in_(statuses or ["SENT", "COMPLETED"])]
    if after is not None:
        where.append(tuple_(D.c.sent_at, D.c.dispatch_id) < tuple_(after[0], str(after[1])))
    rows = (
        await conn.execute(
            select(D).where(*where).order_by(D.c.sent_at.desc(), D.c.dispatch_id.desc()).limit(size + 1)
        )
    ).all()
    has_more = len(rows) > size
    rows = rows[:size]
    if not rows:
        return [], None

    ev_rows = (
        await conn.execute(
            select(
                E.c.dispatch_id,
                E.c.event_id,
                E.c.type,
                E.c.started_at,
                E.c.appearance,
                C.c.name.label("camera_name"),
                C.c.site,
                E.c.quick_result["summary"].astext.label("quick_summary"),
                E.c.clip_result["summary"].astext.label("clip_summary"),
            )
            .select_from(E.outerjoin(C, C.c.camera_id == E.c.camera_id))
            .where(E.c.dispatch_id.in_([r.dispatch_id for r in rows]))
            .order_by(E.c.started_at, E.c.event_id)
        )
    ).all()
    by_dispatch: dict[str, list] = {}
    for e in ev_rows:
        by_dispatch.setdefault(e.dispatch_id, []).append(e)

    items = []
    for r in rows:
        events = by_dispatch.get(r.dispatch_id, [])
        first = events[0] if events else None
        summary = None
        if first is not None:
            summary = first.clip_summary if first.clip_summary is not None else first.quick_summary
        items.append({
            "dispatch_id": r.dispatch_id,
            "status": r.dispatch_status,
            "camera_name": first.camera_name if first else None,
            "site": first.site if first else None,
            "summary": summary,
            "sent_at": r.sent_at,
            "completed_at": r.completed_at,
            "appearance_status": r.appearance_status,
            "events": [
                {"event_id": str(e.event_id), "type": e.type, "started_at": e.started_at, "appearance": e.appearance}
                for e in events
            ],
        })
    last = rows[-1]
    return items, ([last.sent_at, last.dispatch_id] if has_more else None)
