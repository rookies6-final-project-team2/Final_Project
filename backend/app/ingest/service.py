"""MQTT 메시지 1건을 검증하고 저장한다 (WBS 3.14).

구독 루프(app/mqtt/subscriber.py)가 받은 메시지를 handle()로 넘긴다.
- 토픽은 cctv/{camera_id}/{detections|events|status}만 처리한다.
- 토픽과 payload의 camera_id가 다르거나, 등록되지 않은 camera_id면 경고 로그 후 버린다.
- events·status는 DB 연결이 끊겨 있으면 다시 연결될 때까지 재시도한다(DB 재부팅·아침 기동).
- detections는 버퍼에 모아 주기적으로 한 번에 저장한다. 실패한 묶음은 버린다(QoS 0, 다음 프레임이 바로 옴).
- 저장 트랜잭션이 커밋된 뒤 훅(event_hooks·status_hooks)을 부른다. 3.15 SSE(S-01)가 여기에 붙는다.
  훅이 받은 값으로 API를 조회하면 이미 저장된 값이 보인다.
- detections는 DB 버퍼와 따로 detection_hooks(동기 함수)를 부른다. 3.15 S-02 실시간 검출이 붙는다.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypeVar

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.db.models import Camera
from app.ingest.detections import insert_frames, to_row
from app.ingest.events import (
    EventSaved,
    SaveResult,
    close_open_events_offline,
    now_ms,
    upsert_event,
)
from app.ingest.status import save_engine_status, to_engine_status
from app.mqtt.schemas import (
    DetectionsMessage,
    EventMessage,
    InvalidMessage,
    StatusMessage,
    parse,
    unknown_enums,
)

log = logging.getLogger(__name__)

T = TypeVar("T")


@dataclass(frozen=True)
class CameraStatusSaved:
    """status 저장(커밋) 직후 훅(3.15 SSE camera.status)에 넘기는 값."""

    camera_id: str
    engine_status: dict


EventHook = Callable[[EventSaved], Awaitable[None]]
StatusHook = Callable[[CameraStatusSaved], Awaitable[None]]
# 받은 즉시 부르는 동기 함수. DB 저장과 별개이고 저장 경로를 막지 않게 await하지 않는다.
DetectionHook = Callable[[DetectionsMessage], None]


def is_connection_error(e: BaseException) -> bool:
    """DB가 꺼져 있거나 연결이 끊긴 오류인지. 이때만 재시도한다."""
    if isinstance(e, (OSError, OperationalError, InterfaceError)):
        return True
    return isinstance(e, DBAPIError) and e.connection_invalidated


class Ingestor:
    """MQTT 메시지 저장기. 프로세스에 하나만 둔다."""

    def __init__(
        self,
        engine: AsyncEngine,
        *,
        retry_interval: float = 3.0,
        camera_refresh_sec: float = 30.0,
        flush_interval: float = 1.0,
        max_batch: int = 500,
        max_buffer: int = 10_000,
    ) -> None:
        self.engine = engine
        self.retry_interval = retry_interval
        self.camera_refresh_sec = camera_refresh_sec
        self.flush_interval = flush_interval
        self.max_batch = max_batch
        self.max_buffer = max_buffer

        self.cameras: set[str] = set()
        self._cameras_loaded_at = float("-inf")
        self._warned_cameras: set[str] = set()
        # 카메라별 마지막으로 받은 detections의 ts (engine_offline ended_at 계산용, 메모리 보관)
        self.last_detection_ts: dict[str, int] = {}
        self._buffer: list[dict] = []
        self._flush_lock = asyncio.Lock()

        self.event_hooks: list[EventHook] = []
        self.status_hooks: list[StatusHook] = []
        self.detection_hooks: list[DetectionHook] = []

    # ---------- DB ----------

    async def _with_retry(self, what: str, fn: Callable[[AsyncConnection], Awaitable[T]]) -> T:
        """한 트랜잭션으로 fn을 실행한다. 연결 오류면 될 때까지 재시도한다."""
        while True:
            try:
                async with self.engine.begin() as conn:
                    return await fn(conn)
            except Exception as e:
                if not is_connection_error(e):
                    raise
                log.warning("DB 연결 실패(%s), %.0f초 뒤 재시도: %s", what, self.retry_interval, e)
                await asyncio.sleep(self.retry_interval)

    async def load_cameras(self) -> None:
        """등록된 camera_id 목록을 읽는다. DB가 뜰 때까지 기다린다."""

        async def fn(conn: AsyncConnection) -> set[str]:
            return set((await conn.execute(select(Camera.camera_id))).scalars())

        self.cameras = await self._with_retry("카메라 목록", fn)
        self._cameras_loaded_at = asyncio.get_running_loop().time()
        log.info("등록 카메라: %s", sorted(self.cameras) or "-")

    async def _is_registered(self, camera_id: str) -> bool:
        if camera_id in self.cameras:
            return True
        # 시드를 나중에 돌린 경우를 위해 가끔 다시 읽는다
        if asyncio.get_running_loop().time() - self._cameras_loaded_at >= self.camera_refresh_sec:
            await self.load_cameras()
            if camera_id in self.cameras:
                return True
        if camera_id not in self._warned_cameras:
            self._warned_cameras.add(camera_id)
            log.warning("등록되지 않은 camera_id=%r 메시지는 저장하지 않습니다(이후 같은 카메라는 로그 생략)", camera_id)
        return False

    # ---------- 메시지 ----------

    async def handle(self, topic: str, payload: bytes, recv_ms: int | None = None) -> str:
        """메시지 1건 처리. 결과 문자열(테스트·디버그용)을 돌려준다."""
        recv_ms = now_ms() if recv_ms is None else recv_ms
        parts = topic.split("/")
        if len(parts) != 3 or parts[0] != "cctv" or parts[2] not in ("detections", "events", "status"):
            log.debug("처리하지 않는 토픽: %s", topic)
            return "skipped_topic"
        topic_camera, kind = parts[1], parts[2]

        try:
            msg = parse(kind, payload)
        except InvalidMessage as e:
            log.warning("버림 %s: %s", topic, e)
            return "invalid"

        if msg.camera_id != topic_camera:
            log.warning("버림 %s: payload camera_id=%r가 토픽과 다름", topic, msg.camera_id)
            return "camera_mismatch"
        if not await self._is_registered(msg.camera_id):
            return "unregistered_camera"

        unknown = unknown_enums(msg)
        if unknown:
            # 저장은 하고 후속 처리는 건너뛴다(MQTT 규격서 1.4, 4.3)
            log.warning("모르는 열거값 %s: %s (저장만 함)", topic, ", ".join(unknown))

        if isinstance(msg, DetectionsMessage):
            return self._buffer_detection(msg)
        if isinstance(msg, EventMessage):
            return await self._save_event(msg, notify=not unknown)
        if isinstance(msg, StatusMessage):
            return await self._save_status(msg, recv_ms, notify=not unknown)
        raise AssertionError(kind)

    async def _save_event(self, msg: EventMessage, notify: bool) -> str:
        now = now_ms()

        async def fn(conn: AsyncConnection) -> tuple[SaveResult, EventSaved | None]:
            return await upsert_event(conn, msg, now)

        try:
            # _with_retry가 끝나면 트랜잭션은 커밋된 상태다. 훅은 그 뒤에 부른다.
            result, saved = await self._with_retry("events", fn)
        except Exception:
            log.exception("events 저장 실패 event_id=%s seq=%s", msg.event_id, msg.seq)
            return "error"
        if saved is None:
            log.debug("무시 event_id=%s seq=%s (중복·이전 seq·종료 뒤)", msg.event_id, msg.seq)
        elif notify:
            await self._notify_event(saved)
        return result.value

    async def _save_status(self, msg: StatusMessage, recv_ms: int, notify: bool) -> str:
        engine_status = to_engine_status(msg, recv_ms)
        now = now_ms()
        last_det = self.last_detection_ts.get(msg.camera_id)

        async def fn(conn: AsyncConnection) -> list[EventSaved]:
            await save_engine_status(conn, msg.camera_id, engine_status)
            if msg.state == "offline":
                return await close_open_events_offline(conn, msg.camera_id, last_det, now)
            return []

        try:
            closed = await self._with_retry("status", fn)
        except Exception:
            log.exception("status 저장 실패 camera_id=%s", msg.camera_id)
            return "error"
        if closed:
            log.info("엔진 offline: %s 진행 중 이벤트 %d건을 engine_offline으로 닫음", msg.camera_id, len(closed))
        for saved in closed:
            await self._notify_event(saved)
        if notify:
            for hook in self.status_hooks:
                await self._call_hook(hook, CameraStatusSaved(msg.camera_id, engine_status))
        return "status_saved"

    def _buffer_detection(self, msg: DetectionsMessage) -> str:
        self.last_detection_ts[msg.camera_id] = msg.ts
        if len(self._buffer) >= self.max_buffer:
            # DB가 오래 멈춘 경우 메모리가 무한히 늘지 않게 오래된 것부터 버림
            del self._buffer[: self.max_batch]
            log.warning("detections 버퍼가 가득 차 오래된 %d건을 버렸습니다", self.max_batch)
        self._buffer.append(to_row(msg))
        for hook in self.detection_hooks:
            try:
                hook(msg)
            except Exception:
                log.exception("detections 훅 실패: %r", hook)
        return "buffered"

    async def flush(self) -> int:
        """버퍼의 detections를 저장한다. 실패한 묶음은 버린다."""
        async with self._flush_lock:
            saved = 0
            while self._buffer:
                batch = self._buffer[: self.max_batch]
                del self._buffer[: self.max_batch]
                try:
                    async with self.engine.begin() as conn:
                        saved += await insert_frames(conn, batch)
                except Exception as e:
                    log.warning("detections %d건 저장 실패(버림): %s", len(batch), e)
            return saved

    async def run_flusher(self) -> None:
        """flush_interval마다 버퍼를 저장한다."""
        while True:
            await asyncio.sleep(self.flush_interval)
            await self.flush()

    # ---------- 훅 ----------

    async def _notify_event(self, saved: EventSaved) -> None:
        for hook in self.event_hooks:
            await self._call_hook(hook, saved)

    @staticmethod
    async def _call_hook(hook: Callable[[T], Awaitable[None]], value: T) -> None:
        try:
            await hook(value)
        except Exception:
            log.exception("저장 후 훅 실패: %r", hook)
