"""E-01 GET /api/v1/events 이벤트 목록 (API 설계서 v0.7 보완 2.3·2.4·7.1).

- 같은 키를 반복하면 OR, 다른 키끼리는 AND. 형식·값이 잘못되면 400 INVALID_PARAMETER.
- sort: desc(기본, 시작 최신순) · asc(시작 과거순) · priority(NORMAL 먼저, 같으면 시작 최신순)
- updated_since가 있으면 sort와 상관없이 updated_at·event_id 오름차순(SSE 재연결 후 변경분 조회)
- from·to는 started_at 범위이고 양 끝을 포함한다.
- 1차에는 VLM·출동·라벨이 없어 quick_status·clip_status·priority는 저장값, 나머지는 null이다.

E-02 GET /api/v1/events/{event_id} 이벤트 상세 (API 설계서 7.2). clip은 Playback 녹화 구간이고
clip.url(S3)과 snapshot은 아직 null이다. 녹화 조회에 실패해도 나머지 정보는 응답하고 clip.status만 error로 둔다.
"""

import logging
import re
import uuid
from dataclasses import asdict
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel

from app.api.cursor import decode_cursor, encode_cursor
from app.api.errors import ApiError, invalid_parameter
from app.playback.client import PlaybackError
from app.playback.ranges import event_window
from app.playback.service import Clip, load_clip
from app.query.detections import get_event_detections
from app.query.events import SORTS, EventFilters, get_event_detail, list_events

log = logging.getLogger(__name__)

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


# ---------- E-02 이벤트 상세 ----------


class QuickResult(BaseModel):
    status: str
    summary: str | None
    confidence: float | None


class TimeRange(BaseModel):
    start_at: int
    end_at: int


class EventClip(BaseModel):
    start_at: int
    end_at: int
    status: str
    segments: list[TimeRange]
    gaps: list[TimeRange]
    url: str | None


class EventSnapshot(BaseModel):
    ts: int
    url: str
    track_id: int
    bbox: list[float]


class ClipAssessment(BaseModel):
    status: str
    attempt: int
    # VLM 결과 객체를 그대로 돌려준다(VLM 입출력 명세가 확정되면 모델로 바꾼다)
    last_success: dict[str, Any] | None


class EventReview(BaseModel):
    status: ReviewStatus
    reviewed_by: str | None
    reviewed_at: int | None


class EventDispatch(BaseModel):
    dispatch_id: str
    status: str
    event_ids: list[str]
    assignee: str | None
    assigned_at: int | None
    sent_at: int | None
    completed_at: int | None
    appearance_status: str | None


class OperatorLabelInfo(BaseModel):
    label: str
    false_positive_type: str | None
    memo: str | None
    labeled_by: str | None
    labeled_at: int | None


class EventDetail(BaseModel):
    event_id: str
    camera_id: str
    camera_name: str | None
    is_ir: bool
    track_id: int
    roi_id: str
    type: str
    state: str
    rule: Any
    entered_at: int
    started_at: int
    ended_at: int | None
    end_reason: str | None
    updated_at: int
    priority: str
    quick: QuickResult
    appearance: Any
    clip: EventClip | None
    snapshot: EventSnapshot | None
    clip_assessment: ClipAssessment | None
    suspected_false_positive: bool
    review: EventReview
    dispatch: EventDispatch | None
    operator_label: OperatorLabelInfo | None


@router.get("/events/{event_id}", response_model=EventDetail)
async def get_event(request: Request, event_id: str):
    try:
        key = uuid.UUID(event_id)
    except ValueError:
        raise invalid_parameter("event_id는 UUID 형식이어야 합니다.") from None

    async with request.app.state.engine.connect() as conn:
        detail = await get_event_detail(conn, key)
    if detail is None:
        raise ApiError(404, "EVENT_NOT_FOUND", "해당 이벤트가 없습니다.")

    # 녹화 반영을 최대 2초 기다릴 수 있어 DB 연결을 반환한 뒤 조회한다.
    window = event_window(detail["entered_at"], detail["started_at"], detail["ended_at"])
    stream_path = detail.pop("stream_path")
    try:
        clip = await load_clip(request.app.state.playback, detail["camera_id"], stream_path, window)
    except PlaybackError as e:
        # 영상 서버가 꺼져 있어도(매일 18시 이후) 이벤트·판정·출동 정보는 볼 수 있어야 한다.
        log.warning("E-02 녹화 조회 실패 event_id=%s: %s", key, e)
        clip = Clip("error")
    detail["clip"] = {**asdict(window), **asdict(clip), "url": None}
    return detail


# ---------- E-03 이벤트 대상 검출 ----------


class DetectionFrameItem(BaseModel):
    ts: int
    bbox: list[float] | None
    conf: float | None


class DetectionGap(BaseModel):
    start_ts: int
    end_ts: int


class EventDetections(BaseModel):
    event_id: str
    width: int | None  # 검출 원본이 하나도 없으면 null
    height: int | None
    frames: list[DetectionFrameItem]
    gaps: list[DetectionGap]


@router.get("/events/{event_id}/detections", response_model=EventDetections)
async def get_detections(
    request: Request,
    event_id: str,
    step: Annotated[int, Query(ge=1)] = 1,
):
    """E-03 (API 설계서 7.3). 이벤트 대상 한 명의 재생 범위 bbox와 검출 공백. app/query/detections.py 참고."""
    try:
        key = uuid.UUID(event_id)
    except ValueError:
        raise invalid_parameter("event_id는 UUID 형식이어야 합니다.") from None
    async with request.app.state.engine.connect() as conn:
        body = await get_event_detections(conn, key, step)
    if body is None:
        raise ApiError(404, "EVENT_NOT_FOUND", "해당 이벤트가 없습니다.")
    return body
