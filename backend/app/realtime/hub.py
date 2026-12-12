"""S-01 실시간 알림 허브 (API 설계서 v0.7 보완 4장).

MQTT 저장(커밋) 직후 훅이 publish()를 부르고, GET /api/v1/stream 연결마다 Subscription 하나가
메시지를 받아 간다. uvicorn 워커가 1개라 프로세스 메모리로 충분하다(워커를 늘리면 버퍼가 나뉨).

- SSE id: 프로세스 시작 시각(epoch ms)부터 1씩 늘린다. 백엔드를 다시 띄워도 id가 줄지 않아,
  재시작 전 Last-Event-ID는 버퍼 밖으로 판단된다.
- 링 버퍼: 최근 BUFFER_SIZE건. Last-Event-ID로 재연결하면 그 다음 것부터 다시 보낸다.
  버퍼 밖이면 다시 보내지 않고 새 메시지부터 보낸다. 웹은 재연결마다 E-01 updated_since로 맞춘다.
- camera.status: 받을 때마다 지금 연결된 구독자에게 보내되, 버퍼(재전송 대상)에는 카메라 state가
  바뀐 것만 id를 붙여 넣는다. state가 같은 status는 id 없이 보낸다. 재연결 후 최신 값은 C-01로 맞춘다.
- 느린 구독자: 큐(QUEUE_SIZE건)가 넘치면 그 구독자만 끊는다. 브라우저 EventSource가
  Last-Event-ID로 다시 붙어 버퍼에서 이어 받는다. 다른 구독자와 MQTT 저장에는 영향이 없다.
- publish()는 await 없이 끝난다(put_nowait). 저장 경로를 막지 않는다.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from app.ingest.events import EventSaved, SaveResult, now_ms
from app.ingest.service import CameraStatusSaved

log = logging.getLogger(__name__)

BUFFER_SIZE = 1000
QUEUE_SIZE = 100

_MISSING = object()


@dataclass(frozen=True)
class SseMessage:
    """보낼 알림 하나. id가 None이면 버퍼에 넣지 않은(재전송하지 않는) 메시지다."""

    event: str
    data: dict[str, Any]
    id: int | None
    camera_id: str | None


class Subscription:
    """GET /stream 연결 하나의 수신 큐."""

    def __init__(self, camera_ids: Iterable[str] | None, queue_size: int) -> None:
        self.camera_ids = frozenset(camera_ids) if camera_ids else None
        self._queue: asyncio.Queue[SseMessage | None] = asyncio.Queue(maxsize=queue_size + 1)
        self._queue_size = queue_size
        self.closed = False

    def wants(self, msg: SseMessage) -> bool:
        return self.camera_ids is None or msg.camera_id is None or msg.camera_id in self.camera_ids

    def offer(self, msg: SseMessage) -> bool:
        """큐에 넣는다. 넘치면 구독을 닫고 False."""
        if self.closed:
            return False
        if self._queue.qsize() >= self._queue_size:
            self.close()
            return False
        self._queue.put_nowait(msg)
        return True

    def close(self) -> None:
        """남은 메시지를 버리고 스트림을 끝낸다(next()가 None을 돌려줌)."""
        if self.closed:
            return
        self.closed = True
        while not self._queue.empty():
            self._queue.get_nowait()
        self._queue.put_nowait(None)

    async def next(self) -> SseMessage | None:
        """다음 메시지. 구독이 닫히면 None."""
        return await self._queue.get()


class SseHub:
    def __init__(
        self,
        *,
        buffer_size: int = BUFFER_SIZE,
        queue_size: int = QUEUE_SIZE,
        first_id: int | None = None,
    ) -> None:
        self._next_id = now_ms() if first_id is None else first_id
        self._buffer: deque[SseMessage] = deque(maxlen=buffer_size)
        self._queue_size = queue_size
        self._subs: set[Subscription] = set()
        # 카메라별 마지막으로 알린 state (camera.status 버퍼 여부 판단용)
        self._camera_state: dict[str, Any] = {}

    @property
    def subscriber_count(self) -> int:
        return len(self._subs)

    # ---------- 발행 ----------

    def publish(
        self, event: str, data: dict[str, Any], camera_id: str | None, *, buffered: bool = True
    ) -> SseMessage:
        msg_id = None
        if buffered:
            msg_id = self._next_id
            self._next_id += 1
        msg = SseMessage(event, data, msg_id, camera_id)
        if buffered:
            self._buffer.append(msg)
        for sub in list(self._subs):
            if sub.wants(msg) and not sub.offer(msg):
                self._subs.discard(sub)
                log.warning("SSE 구독자 큐가 가득 차 연결을 끊습니다(재연결하면 버퍼에서 이어 받음)")
        return msg

    # ---------- 구독 ----------

    def subscribe(
        self, last_event_id: str | None, camera_ids: Iterable[str] | None = None
    ) -> tuple[list[SseMessage], Subscription]:
        """재전송할 메시지와 새 구독을 함께 돌려준다.

        await 없이 한 번에 처리하므로 재전송분과 새 메시지 사이에 빠지는 메시지가 없다.
        """
        sub = Subscription(camera_ids, self._queue_size)
        replay = [m for m in self._replay_after(last_event_id) if sub.wants(m)]
        self._subs.add(sub)
        return replay, sub

    def unsubscribe(self, sub: Subscription) -> None:
        self._subs.discard(sub)

    def close_all(self) -> None:
        """서버 종료 때 모든 스트림을 끝낸다."""
        for sub in list(self._subs):
            sub.close()
        self._subs.clear()

    def _replay_after(self, last_event_id: str | None) -> list[SseMessage]:
        if last_event_id is None:
            return []
        try:
            last = int(last_event_id.strip())
        except ValueError:
            # EventSource는 오류 응답을 처리하지 못하므로 무시하고 새로 시작한다
            return []
        if not self._buffer:
            return []
        oldest = self._buffer[0].id
        assert oldest is not None
        if last < oldest - 1:
            # 버퍼 밖(오래 끊겼거나 서버 재시작 전 id): 다시 보내지 않는다
            return []
        return [m for m in self._buffer if m.id is not None and m.id > last]

    # ---------- Ingestor 훅 ----------

    async def on_event_saved(self, saved: EventSaved) -> None:
        """event.created(첫 저장) / event.updated(update·end·engine_offline 종료)."""
        if saved.result is SaveResult.CREATED:
            data = {
                "event_id": saved.event_id,
                "camera_id": saved.camera_id,
                "type": saved.type,
                "track_id": saved.track_id,
                "started_at": saved.started_at,
                "updated_at": saved.updated_at,
                "priority": saved.priority,
                "review_status": saved.review_status,
            }
            self.publish("event.created", data, saved.camera_id)
        else:
            data = {
                "event_id": saved.event_id,
                "updated_at": saved.updated_at,
                "priority": saved.priority,
            }
            self.publish("event.updated", data, saved.camera_id)

    async def on_status_saved(self, saved: CameraStatusSaved) -> None:
        """camera.status. state가 바뀐 것만 버퍼에 넣는다(백엔드 기동 후 첫 status 포함)."""
        state = saved.engine_status.get("state")
        data = {
            "camera_id": saved.camera_id,
            "status": state,
            "last_frame_ts": saved.engine_status.get("last_frame_ts"),
        }
        changed = self._camera_state.get(saved.camera_id, _MISSING) != state
        self._camera_state[saved.camera_id] = state
        self.publish("camera.status", data, saved.camera_id, buffered=changed)
