"""C-01 카메라 목록 조회 (API 설계서 v0.7 보완 5장, DB 설계서 2.1 cameras)."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.models import Camera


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
