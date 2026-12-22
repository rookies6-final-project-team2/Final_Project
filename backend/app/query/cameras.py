"""C-01 카메라 목록과 R-01 ROI 설정 조회 (API 설계서 5·6장, DB 설계서 2.1 cameras)."""

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.models import Camera
from app.roi_defaults import default_roi_config

log = logging.getLogger(__name__)


def webrtc_url(base: str | None, stream_path: str) -> str | None:
    """WHEP 주소 = {WEBRTC_BASE_URL}/{stream_path}/whep. 기준 주소가 없으면 None."""
    if not base:
        return None
    return f"{base}/{stream_path}/whep"


def to_item(row, base: str | None) -> dict[str, Any]:
    # engine_status는 가장 최근 MQTT status. 첫 status 전에는 null이라 status·last_frame_ts도 null
    status = row.engine_status if isinstance(row.engine_status, dict) else {}
    return {
        "camera_id": row.camera_id,
        "name": row.name,
        "site": row.site,
        "is_ir": row.is_ir,
        "webrtc_url": webrtc_url(base, row.stream_path),
        "status": status.get("state"),
        "last_frame_ts": status.get("last_frame_ts"),
    }


async def list_cameras(conn: AsyncConnection, base: str | None) -> list[dict[str, Any]]:
    stmt = select(
        Camera.camera_id,
        Camera.name,
        Camera.site,
        Camera.is_ir,
        Camera.stream_path,
        Camera.engine_status,
    ).order_by(Camera.camera_id)
    return [to_item(r, base) for r in await conn.execute(stmt)]


async def get_roi_config(conn: AsyncConnection, camera_id: str) -> dict[str, Any] | None:
    """미등록 카메라는 None, 설정이 없는 등록 카메라는 시드 기본값을 반환한다."""
    stmt = select(Camera.roi_config).where(Camera.camera_id == camera_id)
    row = (await conn.execute(stmt)).one_or_none()
    if row is None:
        return None

    config = row.roi_config if row.roi_config is not None else default_roi_config()
    version = config.get("config_version")
    common = config.get("common")
    rois = config.get("rois")
    if rois is None:
        if version is None:
            rois = default_roi_config()["rois"]
        else:
            # 저장된 구역이 누락된 경우 화면 전체가 설정된 것처럼 표시하지 않는다.
            log.warning("카메라 %s ROI 설정에 rois 누락 (버전 %s)", camera_id, version)
            rois = []
    return {
        "camera_id": camera_id,
        "config_version": version,
        "updated_at": config.get("updated_at"),
        "common": None if common is None else {
            "track_lost_ms": common.get("track_lost_ms"),
            "cooldown_ms": common.get("cooldown_ms"),
        },
        "rois": rois,
        "applied": None,  # 엔진 적용 상태는 MQTT 연동 시 채운다.
    }
