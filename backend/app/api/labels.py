"""L-01 PUT·DELETE /api/v1/events/{event_id}/label 관제 라벨 저장·삭제 (API 설계서 7.5).

- 같은 이벤트에 다시 보내면 덮어쓴다. 저장 커밋 뒤 S-01 event.updated를 보낸다.
- PERSON에 false_positive_type이 함께 오면 버리고 null로 저장한다.
- DELETE는 라벨이 없어도 204다. 실제로 지운 경우에만 event.updated를 보낸다.
- 로그인(3.27) 전에는 labeled_by가 null이고 권한 확인(403)이 없다.

L-02 GET /api/v1/labels 라벨 목록. 발생 시각이 오래된 순이고, label을 생략하면 라벨이 있는 이벤트만 돌려준다.
"""

import uuid
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, model_validator

from app.api.cursor import decode_cursor, encode_cursor
from app.api.errors import ApiError, invalid_parameter
from app.api.events import LabelFilter, check_camera_ids
from app.api.snapshots import snapshot_settings
from app.ingest.events import now_ms
from app.query.events import EventFilters
from app.query.labels import LABEL_SORT, delete_label, list_labels, save_label
from app.snapshots import with_url

router = APIRouter(prefix="/api/v1", tags=["labels"])

Label = Literal["PERSON", "FALSE_POSITIVE"]
FalsePositiveType = Literal["mannequin", "image_screen", "reflection_shadow", "object", "animal", "other"]


class LabelRequest(BaseModel):
    label: Label
    false_positive_type: FalsePositiveType | None = None
    memo: str | None = None

    @model_validator(mode="after")
    def check_type(self) -> Self:
        """오탐이면 종류를 필수로 받고, 사람이면 종류를 버린다."""
        if self.label == "PERSON":
            self.false_positive_type = None
        elif self.false_positive_type is None:
            raise ValueError("오탐이면 false_positive_type이 필요합니다.")
        return self


class LabelResponse(BaseModel):
    event_id: str
    label: Label
    false_positive_type: FalsePositiveType | None
    memo: str | None
    labeled_by: str | None
    labeled_at: int


def _event_key(event_id: str) -> uuid.UUID:
    """경로의 event_id를 UUID로 바꾼다. 형식이 틀리면 400."""
    try:
        return uuid.UUID(event_id)
    except ValueError:
        raise invalid_parameter("event_id는 UUID 형식이어야 합니다.") from None


def _event_not_found() -> ApiError:
    """없는 이벤트에 쓰는 404 오류."""
    return ApiError(404, "EVENT_NOT_FOUND", "해당 이벤트가 없습니다.")


def _notify(request: Request, key: uuid.UUID, row, now: int) -> None:
    """S-01 event.updated를 보낸다. 커밋이 끝난 뒤에 부른다."""
    data = {"event_id": str(key), "updated_at": now, "priority": row.priority}
    request.app.state.hub.publish("event.updated", data, row.camera_id)


@router.put("/events/{event_id}/label", response_model=LabelResponse)
async def put_label(request: Request, event_id: str, body: LabelRequest):
    """L-01 라벨 저장(덮어쓰기)."""
    key = _event_key(event_id)
    now = now_ms()
    async with request.app.state.engine.begin() as conn:
        row = await save_label(conn, key, body.label, body.false_positive_type, body.memo, now)
    if row is None:
        raise _event_not_found()
    # 커밋이 끝난 뒤에 알린다. 먼저 알리면 다른 화면이 바뀌기 전 값을 읽을 수 있다.
    _notify(request, key, row, now)
    return {"event_id": str(key), **body.model_dump(), "labeled_by": None, "labeled_at": now}


@router.delete("/events/{event_id}/label", status_code=204)
async def remove_label(request: Request, event_id: str):
    """L-01 라벨 삭제."""
    key = _event_key(event_id)
    now = now_ms()
    async with request.app.state.engine.begin() as conn:
        found, row = await delete_label(conn, key, now)
    if not found:
        raise _event_not_found()
    if row is not None:
        _notify(request, key, row, now)
    return Response(status_code=204)


# ---------- L-02 라벨 목록 ----------


class LabelSnapshot(BaseModel):
    ts: int
    url: str


class LabelItem(BaseModel):
    event_id: str
    camera_id: str
    type: str
    started_at: int
    label: str | None
    false_positive_type: str | None
    memo: str | None
    labeled_by: str | None
    labeled_at: int | None
    snapshot: LabelSnapshot | None
    bbox: list[float] | None
    quick_status: str
    vlm_is_false_positive: bool | None


class LabelListResponse(BaseModel):
    items: list[LabelItem]
    next_cursor: str | None


@router.get("/labels", response_model=LabelListResponse)
async def get_labels(
    request: Request,
    camera_id: Annotated[list[str] | None, Query()] = None,
    label: Annotated[LabelFilter | None, Query()] = None,
    false_positive_type: Annotated[list[FalsePositiveType] | None, Query()] = None,
    from_: Annotated[int | None, Query(alias="from")] = None,
    to: Annotated[int | None, Query()] = None,
    cursor: Annotated[str | None, Query()] = None,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    """L-02 라벨 목록."""
    if from_ is not None and to is not None and from_ > to:
        raise invalid_parameter("from은 to보다 클 수 없습니다.")
    filters = EventFilters(
        camera_ids=check_camera_ids(camera_id),
        labels=[label] if label else [],
        from_ms=from_,
        to_ms=to,
    )
    after = decode_cursor(cursor, LABEL_SORT.name, LABEL_SORT.key_types) if cursor else None
    async with request.app.state.engine.connect() as conn:
        items, next_keys = await list_labels(conn, filters, false_positive_type or [], after, size)
    settings = snapshot_settings(request)
    for item in items:
        item["snapshot"] = with_url(item["snapshot"], settings)
    return {
        "items": items,
        "next_cursor": encode_cursor(LABEL_SORT.name, next_keys) if next_keys else None,
    }
