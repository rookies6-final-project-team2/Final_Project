"""detection_frames 저장과 보관 기간 삭제 (DB 설계서 v0.7 보완 2.2).

- 정상 수신한 detections는 이벤트 여부와 관계없이 프레임별로 저장한다. 빈 장면은 objects: [].
- 같은 (camera_id, engine_run_id, frame_seq)는 한 번만 저장한다(ON CONFLICT DO NOTHING).
- recv_ts 기준 보관 기간이 지난 행을 주기적으로 지운다. 1회 삭제 행 수에 상한을 둔다.
"""

import logging

from sqlalchemy import delete, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.models import DetectionFrame
from app.mqtt.schemas import DetectionsMessage

log = logging.getLogger(__name__)


def to_row(msg: DetectionsMessage) -> dict:
    return {
        "camera_id": msg.camera_id,
        "engine_run_id": msg.engine_run_id,
        "frame_seq": msg.frame_seq,
        "ts": msg.ts,
        "recv_ts": msg.recv_ts,
        "ts_source": msg.ts_source,
        "width": msg.width,
        "height": msg.height,
        "objects": msg.objects,
    }


async def insert_frames(conn: AsyncConnection, rows: list[dict]) -> int:
    """여러 프레임을 한 번에 넣는다. 이미 있는 프레임은 건너뛴다. 새로 넣은 행 수를 돌려준다."""
    if not rows:
        return 0
    stmt = (
        insert(DetectionFrame)
        .values(rows)
        .on_conflict_do_nothing(
            index_elements=[
                DetectionFrame.camera_id,
                DetectionFrame.engine_run_id,
                DetectionFrame.frame_seq,
            ]
        )
    )
    result = await conn.execute(stmt)
    return result.rowcount


async def delete_expired_frames(conn: AsyncConnection, cutoff_recv_ts: int, limit: int) -> int:
    """recv_ts < cutoff인 행을 최대 limit개 지운다. (recv_ts) 인덱스를 쓴다."""
    pk = tuple_(DetectionFrame.camera_id, DetectionFrame.engine_run_id, DetectionFrame.frame_seq)
    targets = (
        select(DetectionFrame.camera_id, DetectionFrame.engine_run_id, DetectionFrame.frame_seq)
        .where(DetectionFrame.recv_ts < cutoff_recv_ts)
        .order_by(DetectionFrame.recv_ts)
        .limit(limit)
    )
    result = await conn.execute(delete(DetectionFrame).where(pk.in_(targets)))
    return result.rowcount
