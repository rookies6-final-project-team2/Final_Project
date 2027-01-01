"""백엔드 진입점 (FastAPI). 실행은 python -m app (backend/README.md).

lifespan에서 MQTT 구독·ROI 발행·detections 저장·보관 기간 삭제·S-02 전송 주기 작업을 돌린다.
REST API·SSE는 /api/v1 아래 라우터로 붙인다(WBS 3.15 1차: H-01, E-01, C-01, S-01, S-02).
- S-01 허브(app.state.hub)는 ingestor의 event_hooks·status_hooks에 붙는다(저장 커밋 뒤 호출).
- S-02(app.state.live)는 ingestor의 detection_hooks에 붙는다(DB 버퍼와 별개). offline이면 박스를 지우려고 status_hooks에도 붙는다.
- 오류 본문은 모두 {"error": {"code", "message"}} (app/api/errors.py).
"""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine

from app.api.auth import router as auth_router
from app.api.cameras import router as cameras_router
from app.api.dispatches import assign_and_notify
from app.api.dispatches import router as dispatches_router
from app.api.errors import install_error_handlers
from app.api.events import router as events_router
from app.api.health import router as health_router
from app.api.labels import router as labels_router
from app.api.stream import router as stream_router
from app.config import (
    MqttSettings,
    PlaybackSettings,
    RetentionSettings,
    RoiSettings,
    SessionSettings,
    database_url,
    live_detections_interval_ms,
)
from app.ingest.cleanup import run_cleanup
from app.ingest.service import Ingestor
from app.mqtt.publisher import RoiPublisher
from app.mqtt.subscriber import run_subscriber
from app.playback.client import PlaybackClient
from app.realtime.hub import SseHub
from app.realtime.live import LiveDetections

log = logging.getLogger(__name__)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    mqtt_settings = MqttSettings.from_env()
    roi_settings = RoiSettings.from_env()
    retention = RetentionSettings.from_env()
    playback = PlaybackClient(PlaybackSettings.from_env())
    session_settings = SessionSettings.from_env()
    engine = create_async_engine(database_url(), pool_pre_ping=True)
    roi_publisher = RoiPublisher(engine, roi_settings)
    ingestor = Ingestor(engine)
    hub = SseHub()
    live = LiveDetections(live_detections_interval_ms())
    ingestor.event_hooks.append(hub.on_event_saved)
    ingestor.status_hooks.append(hub.on_status_saved)
    ingestor.detection_hooks.append(live.on_detection)
    ingestor.status_hooks.append(live.on_status_saved)  # offline이면 S-02 박스 지움
    app.state.engine = engine
    app.state.roi_publisher = roi_publisher
    app.state.ingestor = ingestor
    app.state.hub = hub
    app.state.live = live
    app.state.playback = playback
    app.state.session_settings=session_settings

    try:  # 재시작 전에 요원이 비었는데 배치하지 못한 출동
        await assign_and_notify(engine, hub)
    except Exception:
        log.exception("기동 시 출동 배치 실패(다음 확정·완료 때 다시 배치)")

    tasks = [
        asyncio.create_task(
            run_subscriber(mqtt_settings, ingestor, publisher=roi_publisher), name="mqtt-subscriber"
        ),
        asyncio.create_task(ingestor.run_flusher(), name="detections-flusher"),
        asyncio.create_task(run_cleanup(engine, retention), name="detections-cleanup"),
        asyncio.create_task(live.run_ticker(), name="live-detections"),
    ]
    try:
        yield
    finally:
        hub.close_all()
        live.close_all()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        # 종료 전에 버퍼에 남은 detections 저장
        saved = await ingestor.flush()
        log.info("종료: 남은 detections %d건 저장", saved)
        await playback.aclose()
        await engine.dispose()


app = FastAPI(title="AIVIS backend", lifespan=lifespan)
install_error_handlers(app)
app.include_router(auth_router)
app.include_router(health_router)
app.include_router(events_router)
app.include_router(labels_router)
app.include_router(dispatches_router)
app.include_router(cameras_router)
app.include_router(stream_router)
