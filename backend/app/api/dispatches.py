"""출동 API (API 설계서 8장, 4장 SSE).

D-01 POST /api/v1/dispatches                       관제. 고른 이벤트(1개 이상) 출동 확정 → 빈 요원 자동 배치
D-02 POST /api/v1/events/reject                    관제. 고른 이벤트(1개 이상) 출동 안 함
D-03 GET  /api/v1/dispatches                       출동 요원. 본인에게 배치된 SENT·COMPLETED 출동(발송 최신순)
D-04 POST /api/v1/dispatches/{dispatch_id}/complete 배치된 출동 요원. SENT → COMPLETED, 완료 뒤 대기 출동 배치

SSE(S-01)는 커밋 뒤 보낸다.
- event.reviewed: D-01 확정(이벤트마다) · D-02 새로 출동 안 함이 된 이벤트마다
- dispatch.sent: 요원 배치·발송 직후. event.updated 도 묶인 이벤트마다(출동 상태 갱신)
- dispatch.completed: 완료 직후. event.updated 도 묶인 이벤트마다
S-01 에 아직 인증·역할 필터가 없어(#272) dispatch.* 는 모든 구독자에게 간다. 푸시(P-01)와 인상착의 호출(VLM)은 아직 없다.
"""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field

from app.api.cursor import decode_cursor, encode_cursor
from app.api.dependencies import require_operator, require_responder
from app.api.errors import ApiError, invalid_parameter
from app.ingest.events import now_ms
from app.query.dispatches import (
    AlreadyDispatched,
    AlreadyReviewed,
    AssignedDispatch,
    DispatchNotFound,
    DispatchNotSent,
    EventRef,
    EventsNotFound,
    NotAssignee,
    assign_pending,
    complete_dispatch,
    confirm_dispatch,
    list_my_dispatches,
    reject_events,
)

router = APIRouter(prefix="/api/v1", tags=["dispatches"])

CURSOR_SORT = "dispatches"
DispatchStatus = Literal["SENT", "COMPLETED"]


class EventIdsRequest(BaseModel):
    event_ids: list[str] = Field(min_length=1)


class DispatchResponse(BaseModel):
    dispatch_id: str
    event_ids: list[str]
    status: str
    reviewed_by: str
    reviewed_by_name: str | None
    reviewed_at: int
    assignee: str | None
    assignee_name: str | None
    assigned_at: int | None
    sent_at: int | None
    completed_at: int | None
    appearance_status: str | None


class RejectedEvent(BaseModel):
    event_id: str
    review_status: Literal["REJECTED"]
    reviewed_by: str | None
    reviewed_by_name: str | None
    reviewed_at: int | None


class RejectResponse(BaseModel):
    items: list[RejectedEvent]


class MyDispatchEvent(BaseModel):
    event_id: str
    type: str
    started_at: int
    appearance: Any


class MyDispatch(BaseModel):
    dispatch_id: str
    status: str
    camera_name: str | None
    site: str | None
    summary: str | None
    sent_at: int | None
    completed_at: int | None
    appearance_status: str | None
    events: list[MyDispatchEvent]


class MyDispatchList(BaseModel):
    items: list[MyDispatch]
    next_cursor: str | None


def _event_keys(event_ids: list[str]) -> list[uuid.UUID]:
    """UUID 로 바꾸고 중복을 뺀다(요청 순서 유지). 형식이 틀리면 400."""
    keys: list[uuid.UUID] = []
    for event_id in event_ids:
        try:
            key = uuid.UUID(event_id)
        except ValueError:
            raise invalid_parameter("event_ids는 UUID 형식이어야 합니다.") from None
        if key not in keys:
            keys.append(key)
    return keys


def _events_not_found(exc: EventsNotFound) -> ApiError:
    return ApiError(404, "EVENT_NOT_FOUND", "해당 이벤트가 없습니다.", {"event_ids": exc.event_ids})


# ---------- SSE ----------


def _publish_updated(hub, refs: list[EventRef], now: int) -> None:
    for ref in refs:
        hub.publish("event.updated", {"event_id": ref.event_id, "updated_at": now, "priority": ref.priority}, ref.camera_id)


def publish_sent(hub, assigned: list[AssignedDispatch], now: int) -> None:
    for a in assigned:
        d = a.dispatch
        data = {
            "dispatch_id": d["dispatch_id"], "event_ids": d["event_ids"], "status": d["status"],
            "assignee": d["assignee"], "assignee_name": d["assignee_name"], "sent_at": d["sent_at"],
        }  # fmt: skip
        hub.publish("dispatch.sent", data, None)
        _publish_updated(hub, a.events, now)


async def assign_and_notify(engine, hub) -> list[AssignedDispatch]:
    """대기 출동을 배치하고 dispatch.sent 를 보낸다. 확정·완료와 다른 트랜잭션이라 배치가 실패해도 그 결과는 남는다."""
    now = now_ms()
    async with engine.begin() as conn:
        assigned = await assign_pending(conn, now)
    publish_sent(hub, assigned, now)
    return assigned


async def _assign(request: Request) -> list[AssignedDispatch]:
    return await assign_and_notify(request.app.state.engine, request.app.state.hub)


# ---------- D-01 ----------


@router.post("/dispatches", response_model=DispatchResponse, status_code=201)
async def post_dispatch(
    request: Request,
    response: Response,
    body: EventIdsRequest,
    user: Annotated[dict[str, Any], Depends(require_operator)],
):
    keys = _event_keys(body.event_ids)
    now = now_ms()
    try:
        async with request.app.state.engine.begin() as conn:
            result = await confirm_dispatch(conn, keys, user["user_id"], now)
    except EventsNotFound as exc:
        raise _events_not_found(exc) from None
    except AlreadyDispatched as exc:
        raise ApiError(
            409, "ALREADY_DISPATCHED", "이미 다른 출동에 속한 이벤트가 있습니다.", {"items": exc.items}
        ) from None
    except AlreadyReviewed as exc:
        raise ApiError(
            409, "ALREADY_REVIEWED", "이미 출동 안 함으로 처리된 이벤트가 있습니다.", {"event_ids": exc.event_ids}
        ) from None

    if not result.created:
        response.status_code = 200
        return result.dispatch

    hub = request.app.state.hub
    for ref in result.events:
        data = {
            "event_id": ref.event_id, "review_status": "DISPATCHED",
            "dispatch_id": result.dispatch["dispatch_id"], "updated_at": now,
        }  # fmt: skip
        hub.publish("event.reviewed", data, ref.camera_id)

    assigned = await _assign(request)
    for a in assigned:
        if a.dispatch["dispatch_id"] == result.dispatch["dispatch_id"]:
            return a.dispatch
    return result.dispatch  # 대기 요원이 없으면 PENDING · assignee null


# ---------- D-02 ----------


@router.post("/events/reject", response_model=RejectResponse)
async def post_reject(
    request: Request,
    body: EventIdsRequest,
    user: Annotated[dict[str, Any], Depends(require_operator)],
):
    keys = _event_keys(body.event_ids)
    now = now_ms()
    try:
        async with request.app.state.engine.begin() as conn:
            result = await reject_events(conn, keys, user["user_id"], user.get("name"), now)
    except EventsNotFound as exc:
        raise _events_not_found(exc) from None
    except AlreadyReviewed as exc:
        raise ApiError(
            409, "ALREADY_REVIEWED", "이미 출동 확정된 이벤트가 있습니다.", {"event_ids": exc.event_ids}
        ) from None

    hub = request.app.state.hub
    for ref in result.changed:
        data = {"event_id": ref.event_id, "review_status": "REJECTED", "dispatch_id": None, "updated_at": now}
        hub.publish("event.reviewed", data, ref.camera_id)
    return {"items": result.items}


# ---------- D-03 ----------


@router.get("/dispatches", response_model=MyDispatchList)
async def get_my_dispatches(
    request: Request,
    user: Annotated[dict[str, Any], Depends(require_responder)],
    status: Annotated[list[DispatchStatus] | None, Query()] = None,
    cursor: Annotated[str | None, Query()] = None,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    after = decode_cursor(cursor, CURSOR_SORT, (int,)) if cursor else None
    async with request.app.state.engine.connect() as conn:
        items, next_keys = await list_my_dispatches(conn, user["user_id"], status or [], after, size)
    return {"items": items, "next_cursor": encode_cursor(CURSOR_SORT, next_keys) if next_keys else None}


# ---------- D-04 ----------


@router.post("/dispatches/{dispatch_id}/complete", response_model=DispatchResponse)
async def post_complete(
    request: Request,
    dispatch_id: str,
    user: Annotated[dict[str, Any], Depends(require_responder)],
):
    try:
        key = str(uuid.UUID(dispatch_id))
    except ValueError:
        raise invalid_parameter("dispatch_id는 UUID 형식이어야 합니다.") from None
    now = now_ms()
    try:
        async with request.app.state.engine.begin() as conn:
            result = await complete_dispatch(conn, key, user["user_id"], now)
    except DispatchNotFound:
        raise ApiError(404, "DISPATCH_NOT_FOUND", "해당 출동이 없습니다.") from None
    except NotAssignee:
        raise ApiError(403, "FORBIDDEN", "본인에게 배치된 출동만 완료할 수 있습니다.") from None
    except DispatchNotSent:
        raise ApiError(409, "DISPATCH_NOT_SENT", "아직 발송되지 않은 출동입니다.") from None

    if result.changed:
        d = result.dispatch
        data = {
            "dispatch_id": d["dispatch_id"], "event_ids": d["event_ids"], "status": d["status"],
            "assignee": d["assignee"], "assignee_name": d["assignee_name"], "completed_at": d["completed_at"],
        }  # fmt: skip
        request.app.state.hub.publish("dispatch.completed", data, None)
        _publish_updated(request.app.state.hub, result.events, now)
        await _assign(request)  # 요원이 비었으니 먼저 확정된 대기 출동부터 배치
    return result.dispatch
