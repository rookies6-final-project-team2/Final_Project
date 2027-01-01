"""S-01 GET /api/v1/stream, S-02 GET /api/v1/stream/detections (API 설계서 v0.7 보완 4장·4.1).

text/event-stream. sse-starlette가 30초마다 ping(event: ping, data: {})을 보내고, 클라이언트가 끊기거나
서버가 종료되면 스트림을 끝낸다. 10초 안에 보내지 못하는(TCP가 멈춘) 클라이언트는 끊는다.
1차에는 인증이 없어 모든 연결이 관제 범위 전체를 받는다(역할별 전송은 2차).
"""

import json
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Header, Query, Request
from sse_starlette import EventSourceResponse, ServerSentEvent

from app.api.events import check_camera_ids
from app.realtime.hub import SseHub, SseMessage
from app.realtime.live import LiveDetections

router = APIRouter(prefix="/api/v1", tags=["stream"])

PING_SEC = 30
SEND_TIMEOUT_SEC = 10
SEP = "\n"


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def to_sse(msg: SseMessage) -> ServerSentEvent:
    return ServerSentEvent(
        data=_json(msg.data),
        event=msg.event,
        id=None if msg.id is None else str(msg.id),
        sep=SEP,
    )


def ping_event() -> ServerSentEvent:
    # id 없이 보내 버퍼·재전송 대상에서 뺀다
    return ServerSentEvent(data="{}", event="ping", sep=SEP)


def _response(content: AsyncIterator[ServerSentEvent]) -> EventSourceResponse:
    return EventSourceResponse(
        content,
        ping=PING_SEC,
        ping_message_factory=ping_event,
        send_timeout=SEND_TIMEOUT_SEC,
        sep=SEP,
    )


async def hub_events(
    hub: SseHub, last_event_id: str | None, camera_ids: list[str]
) -> AsyncIterator[ServerSentEvent]:
    """재전송분 → 새 메시지 순서로 내보낸다. 구독이 닫히면(큐 넘침·종료) 끝난다."""
    replay, sub = hub.subscribe(last_event_id, camera_ids or None)
    try:
        for msg in replay:
            yield to_sse(msg)
        while True:
            msg = await sub.next()
            if msg is None:
                return
            yield to_sse(msg)
    finally:
        hub.unsubscribe(sub)


async def live_events(live: LiveDetections, camera_ids: list[str]) -> AsyncIterator[ServerSentEvent]:
    sub = live.subscribe(camera_ids or None)
    try:
        while True:
            batch = await sub.next_batch()
            if batch is None:
                return
            for data in batch:
                yield ServerSentEvent(data=_json(data), event="detections", sep=SEP)
    finally:
        live.unsubscribe(sub)


@router.get("/stream")
async def stream(
    request: Request,
    camera_id: Annotated[list[str] | None, Query()] = None,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
):
    """S-01: event.created · event.updated · event.reviewed · dispatch.sent · dispatch.completed · camera.status · ping."""
    camera_ids = check_camera_ids(camera_id)
    return _response(hub_events(request.app.state.hub, last_event_id, camera_ids))


@router.get("/stream/detections")
async def stream_detections(
    request: Request,
    camera_id: Annotated[list[str] | None, Query()] = None,
):
    """S-02: 카메라별 최신 track_id·bbox (event: detections). Last-Event-ID 재전송 없음."""
    camera_ids = check_camera_ids(camera_id)
    return _response(live_events(request.app.state.live, camera_ids))
