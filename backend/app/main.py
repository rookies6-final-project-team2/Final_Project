"""백엔드 진입점 (FastAPI). 실행은 python -m app (backend/README.md).

lifespan에서 MQTT 구독·detections 저장·보관 기간 삭제 작업을 돌린다.
REST API는 /api/v1 아래 라우터로 붙인다(지금은 H-01 헬스체크만). 나머지 API·SSE는 3.15에서 추가한다. SSE는 app.state.ingestor의 event_hooks·status_hooks에 붙인다.
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine

from app.api.health import router as health_router
from app.config import MqttSettings, RetentionSettings, database_url
from app.ingest.cleanup import run_cleanup
from app.ingest.service import Ingestor
from app.mqtt.subscriber import run_subscriber

log = logging.getLogger(__name__)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    mqtt_settings = MqttSettings.from_env()
    retention = RetentionSettings.from_env()
    engine = create_async_engine(database_url(), pool_pre_ping=True)
    ingestor = Ingestor(engine)
    app.state.ingestor = ingestor

    tasks = [
        asyncio.create_task(run_subscriber(mqtt_settings, ingestor), name="mqtt-subscriber"),
        asyncio.create_task(ingestor.run_flusher(), name="detections-flusher"),
        asyncio.create_task(run_cleanup(engine, retention), name="detections-cleanup"),
    ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        # 종료 전에 버퍼에 남은 detections 저장
        saved = await ingestor.flush()
        log.info("종료: 남은 detections %d건 저장", saved)
        await engine.dispose()


app = FastAPI(title="AIVIS backend", lifespan=lifespan)
app.include_router(health_router)
