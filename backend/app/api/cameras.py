"""C-01 카메라 목록과 R-01·R-02 ROI 설정 조회·저장 (API 설계서 5·6장).

items와 next_cursor=null을 돌려준다. webrtc_url은 .env WEBRTC_BASE_URL + stream_path로 만들고,
값이 없으면 null이다. 원본 RTSP 주소·계정은 내보내지 않는다.
"""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.api.errors import ApiError, camera_not_found
from app.api.params import CameraIdPath
from app.api.roi_schemas import RoiConfigResponse, RoiSaveRequest
from app.config import webrtc_base_url
from app.query.cameras import RoiConfigConflict, get_roi_config, list_cameras, save_roi_config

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


@router.get("/cameras/{camera_id}/rois", response_model=RoiConfigResponse)
async def get_rois(request: Request, camera_id: CameraIdPath):
    async with request.app.state.engine.connect() as conn:
        config = await get_roi_config(conn, camera_id)
    if config is None:
        raise camera_not_found()
    return config


@router.put("/cameras/{camera_id}/rois", response_model=RoiConfigResponse)
async def put_rois(request: Request, camera_id: CameraIdPath, body: RoiSaveRequest):
    # 생략된 schedule과 명시적인 null을 구분해 저장한다.
    payload = body.model_dump(mode="json", exclude_unset=True)
    try:
        async with request.app.state.engine.begin() as conn:
            config = await save_roi_config(conn, camera_id, **payload)
            if config is None:
                raise camera_not_found()
    except RoiConfigConflict as exc:
        raise ApiError(409, "CONFIG_CONFLICT", "다른 사용자가 먼저 저장했습니다.") from exc
    # 트랜잭션 커밋이 끝난 뒤 ID만 등록한다. 브로커 응답은 기다리지 않는다.
    request.app.state.roi_publisher.notify(camera_id)
    return config
