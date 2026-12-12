"""C-01 GET /api/v1/cameras 카메라 목록 (API 설계서 v0.7 보완 5장).

items와 next_cursor=null을 돌려준다. webrtc_url은 .env WEBRTC_BASE_URL + stream_path로 만들고,
값이 없으면 null이다. 원본 RTSP 주소·계정은 내보내지 않는다.
"""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.config import webrtc_base_url
from app.query.cameras import list_cameras

router = APIRouter(prefix="/api/v1", tags=["cameras"])


class CameraItem(BaseModel):
    camera_id: str
    name: str
    site: str
    is_ir: bool
    webrtc_url: str | None
    status: str | None
    last_frame_ts: int | None


class CameraListResponse(BaseModel):
    items: list[CameraItem]
    next_cursor: str | None


@router.get("/cameras", response_model=CameraListResponse)
async def get_cameras(request: Request):
    async with request.app.state.engine.connect() as conn:
        items = await list_cameras(conn, webrtc_base_url())
    return {"items": items, "next_cursor": None}
