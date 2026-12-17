"""detection_frames 보관 기간 삭제 작업 (DB 설계서 v0.7 보완 2.2: recv_ts 기준 5일, 12/17 6시간에서 늘림)."""

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncEngine

from app.config import RetentionSettings
from app.ingest.detections import delete_expired_frames
from app.ingest.events import now_ms

log = logging.getLogger(__name__)


async def cleanup_once(engine: AsyncEngine, settings: RetentionSettings, now: int | None = None) -> int:
    now = now_ms() if now is None else now
    cutoff = now - settings.retention_hours * 3_600_000
    async with engine.begin() as conn:
        deleted = await delete_expired_frames(conn, cutoff, settings.batch_limit)
    if deleted:
        log.info("detection_frames %d행 삭제 (recv_ts < %d)", deleted, cutoff)
    if deleted >= settings.batch_limit:
        log.warning("1회 삭제 상한(%d)에 닿았습니다. 남은 행은 다음 주기에 지웁니다", settings.batch_limit)
    return deleted


async def run_cleanup(engine: AsyncEngine, settings: RetentionSettings) -> None:
    """시작 직후 한 번, 이후 interval_sec마다 지운다. 실패해도 다음 주기에 다시 시도한다."""
    while True:
        try:
            await cleanup_once(engine, settings)
        except Exception as e:
            log.warning("detection_frames 삭제 실패(다음 주기에 재시도): %s", e)
        await asyncio.sleep(settings.interval_sec)
