"""C-01 카메라 목록과 R-01 ROI 설정 조회 (API 설계서 5·6장).

items와 next_cursor=null을 돌려준다. webrtc_url은 .env WEBRTC_BASE_URL + stream_path로 만들고,
값이 없으면 null이다. 원본 RTSP 주소·계정은 내보내지 않는다.
"""

from fastapi import APIRouter, Path, Request
from pydantic import BaseModel, field_validator

from app.api.errors import ApiError
from app.config import webrtc_base_url
from app.query.cameras import get_roi_config, list_cameras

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


class RoiCommon(BaseModel):
    track_lost_ms: int | None
    cooldown_ms: int | None


class Roi(BaseModel):
    roi_id: str
    name: str
    polygon: list[tuple[float, float]]
    enabled: bool
    rules: list[dict]

    @field_validator("rules")
    @classmethod
    def exclude_min_conf(cls, rules: list[dict]) -> list[dict]:
        """규칙별 파라미터는 유지하고 서버 전용 임계값만 응답에서 제외한다."""
        return [{key: value for key, value in rule.items() if key != "min_conf"} for rule in rules]


class RoiConfigResponse(BaseModel):
    camera_id: str
    config_version: int | None
    updated_at: int | None
    common: RoiCommon | None
    rois: list[Roi]
    applied: None  # 엔진 적용 상태 연동 전


@router.get("/cameras/{camera_id}/rois", response_model=RoiConfigResponse)
async def get_rois(request: Request, camera_id: str = Path(pattern=r"^[a-z0-9-]+$")):
    async with request.app.state.engine.connect() as conn:
        config = await get_roi_config(conn, camera_id)
    if config is None:
        raise ApiError(404, "CAMERA_NOT_FOUND", "등록되지 않은 카메라입니다.")
    return config
