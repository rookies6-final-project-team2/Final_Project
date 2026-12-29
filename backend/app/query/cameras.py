"""C-01 카메라 목록과 R-01·R-02 ROI 설정 조회·저장 (API 설계서 5·6장, DB 설계서 2.1 cameras)."""

import logging
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from app.clock import now_ms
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


def _applied_roi(row) -> dict[str, Any] | None:
    """설정 없음(none)과 엔진 적용 상태를 알 수 없는 경우를 구분한다."""
    status = getattr(row, "engine_status", None)
    if not isinstance(status, dict) or status.get("state") == "offline":
        return None
    source = status.get("config_source")
    if source not in ("file", "mqtt", "none"):
        return None
    return {
        "config_source": source,
        "config_version": None if source == "none" else status.get("config_version"),
    }


def _roi_response(camera_id: str, config: dict[str, Any], applied: dict[str, Any] | None) -> dict[str, Any]:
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
        "applied": applied,
    }


async def get_saved_roi_config(conn: AsyncConnection, camera_id: str) -> dict[str, Any] | None:
    """웹 응답 보정 전의 저장값을 읽는다. 미등록은 None, SQL NULL은 빈 설정이다."""
    stmt = select(Camera.roi_config).where(Camera.camera_id == camera_id)
    row = (await conn.execute(stmt)).one_or_none()
    if row is None:
        return None
    return row.roi_config if row.roi_config is not None else {}


async def list_saved_camera_ids(conn: AsyncConnection) -> list[str]:
    """최초 저장 전 시드를 제외하고 복구할 카메라 ID만 조회한다."""
    stmt = select(Camera.camera_id).where(
        Camera.roi_config["config_version"].astext.is_not(None)
    ).order_by(Camera.camera_id)
    return list((await conn.execute(stmt)).scalars())


async def get_roi_config(conn: AsyncConnection, camera_id: str) -> dict[str, Any] | None:
    """미등록 카메라는 None, 설정이 없는 등록 카메라는 시드 기본값을 반환한다."""
    stmt = select(Camera.roi_config, Camera.engine_status).where(Camera.camera_id == camera_id)
    row = (await conn.execute(stmt)).one_or_none()
    if row is None:
        return None
    return _roi_response(camera_id, row.roi_config or {}, _applied_roi(row))


class RoiConfigConflict(Exception):
    """편집을 시작한 뒤 다른 요청이 먼저 설정을 저장했다."""


async def save_roi_config(
    conn: AsyncConnection,
    camera_id: str,
    *,
    config_version: int | None,
    common: dict[str, int],
    rois: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """호출자의 engine.begin() 트랜잭션에서 검증된 전체 설정을 저장한다. 미등록이면 None."""
    stmt = select(Camera.roi_config, Camera.engine_status).where(Camera.camera_id == camera_id).with_for_update()
    row = (await conn.execute(stmt)).one_or_none()
    if row is None:
        return None

    # 잠금 대기 중 먼저 저장된 버전까지 반영해 비교한다. SQL NULL과 {}는 최초 저장이다.
    current = (row.roi_config or {}).get("config_version")
    if current != config_version:
        raise RoiConfigConflict

    config = {
        "config_version": 1 if current is None else current + 1,
        "updated_at": now_ms(),
        "common": common,
        "rois": rois,
    }
    await conn.execute(update(Camera).where(Camera.camera_id == camera_id).values(roi_config=config))
    # 새 설정은 커밋 후 발행하므로 적용 상태는 잠금을 얻을 때 읽은 엔진 보고값이다.
    return _roi_response(camera_id, config, _applied_roi(row))
