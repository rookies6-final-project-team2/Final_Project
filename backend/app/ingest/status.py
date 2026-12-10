"""status 저장 (MQTT 규격서 3.3·4.3, DB 설계서 v0.7 보완 2.1 engine_status)."""

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.models import Camera
from app.mqtt.schemas import StatusMessage


def to_engine_status(msg: StatusMessage, recv_ms: int) -> dict:
    """cameras.engine_status에 넣을 값. 모르는 필드는 뺀다.

    LWT(offline)는 ts가 null이라 받은 시각으로 채운다(3.3).
    """
    status = msg.model_dump()
    if status["ts"] is None:
        status["ts"] = recv_ms
    return status


async def save_engine_status(conn: AsyncConnection, camera_id: str, engine_status: dict) -> None:
    await conn.execute(
        update(Camera).where(Camera.camera_id == camera_id).values(engine_status=engine_status)
    )
