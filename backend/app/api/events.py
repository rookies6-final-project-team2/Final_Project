"""E-01 GET /api/v1/events 이벤트 목록 (API 설계서 v0.7 보완 2.3·2.4·7.1).

- 같은 키를 반복하면 OR, 다른 키끼리는 AND. 형식·값이 잘못되면 400 INVALID_PARAMETER.
- sort: desc(기본, 시작 최신순) · asc(시작 과거순) · priority(NORMAL 먼저, 같으면 시작 최신순)
- updated_since가 있으면 sort와 상관없이 updated_at·event_id 오름차순(SSE 재연결 후 변경분 조회)
- from·to는 started_at 범위이고 양 끝을 포함한다.
- 1차에는 VLM·출동·라벨이 없어 quick_status·clip_status·priority는 저장값, 나머지는 null이다.
"""

import re
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel

from app.api.cursor import decode_cursor, encode_cursor
from app.api.errors import invalid_parameter
from app.query.events import SORTS, EventFilters, list_events

router = APIRouter(prefix="/api/v1", tags=["events"])

CAMERA_ID_RE = re.compile(r"^[a-z0-9-]+$")

EventType = Literal["intrusion", "loitering", "leaving", "fall"]
StateFilter = Literal["open", "closed"]
ReviewStatus = Literal["WAITING", "REJECTED", "DISPATCHED"]
Priority = Literal["NORMAL", "LOW"]
ClipStatus = Literal["PENDING", "DONE", "FAILED", "TIMEOUT"]
LabelFilter = Literal["PERSON", "FALSE_POSITIVE", "none"]
Sort = Literal["desc", "asc", "priority"]


class EventListItem(BaseModel):
    event_id: str
    camera_id: str
    camera_name: str | None
    type: str
    roi_id: str
    track_id: int
    state: str
    started_at: int
    ended_at: int | None
    updated_at: int
    priority: str
    quick_status: str
    clip_status: str | None
    review_status: str
    reviewed_at: int | None
    dispatch_id: str | None
    dispatch_status: str | None
    dispatch_needed: bool | None
    operator_label: str | None
    summary: str | None


class EventListResponse(BaseModel):
    items: list[EventListItem]
    next_cursor: str | None
    total_count: int | None = None


def check_camera_ids(camera_ids: list[str] | None) -> list[str]:
    for camera_id in camera_ids or []:
        if not CAMERA_ID_RE.fullmatch(camera_id):
            raise invalid_parameter("camera_id는 소문자·숫자·하이픈 형식이어야 합니다.")
    return camera_ids or []


@router.get(
    "/events",
    response_model=EventListResponse,
    response_model_exclude_unset=True,  # total_count는 include_total=true일 때만
)
async def get_events(
    request: Request,
    camera_id: Annotated[list[str] | None, Query()] = None,
    type: Annotated[list[EventType] | None, Query()] = None,
    state: Annotated[list[StateFilter] | None, Query()] = None,
    review_status: Annotated[list[ReviewStatus] | None, Query()] = None,
    priority: Annotated[list[Priority] | None, Query()] = None,
    clip_status: Annotated[list[ClipStatus] | None, Query()] = None,
    label: Annotated[list[LabelFilter] | None, Query()] = None,
    from_: Annotated[int | None, Query(alias="from")] = None,
    to: Annotated[int | None, Query()] = None,
    updated_since: Annotated[int | None, Query()] = None,
    sort: Annotated[Sort, Query()] = "desc",
    cursor: Annotated[str | None, Query()] = None,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
    include_total: Annotated[bool, Query()] = False,
):
    if from_ is not None and to is not None and from_ > to:
        raise invalid_parameter("from은 to보다 클 수 없습니다.")
    filters = EventFilters(
        camera_ids=check_camera_ids(camera_id),
        types=type or [],
        states=state or [],
        review_statuses=review_status or [],
        priorities=priority or [],
        clip_statuses=clip_status or [],
        labels=label or [],
        from_ms=from_,
        to_ms=to,
        updated_since=updated_since,
    )
    spec = SORTS["updated" if updated_since is not None else sort]
    after = decode_cursor(cursor, spec.name, spec.key_types) if cursor else None

    async with request.app.state.engine.connect() as conn:
        items, next_keys, total = await list_events(conn, filters, spec, after, size, include_total)

    body = {
        "items": items,
        "next_cursor": encode_cursor(spec.name, next_keys) if next_keys else None,
    }
    if include_total:
        body["total_count"] = total
    return body
