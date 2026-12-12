"""S-02 실시간 검출 (API 설계서 v0.7 보완 4.1).

MQTT detections를 받는 즉시(DB 저장과 별개로) 카메라별 최신 값만 남기고, 주기(기본 0.2초)마다
그 사이 바뀐 카메라의 최신 값을 구독자에게 넘긴다.

- data: camera_id, ts, objects[]: {track_id, bbox}. conf·class·roi_ids는 보내지 않는다.
- objects가 빈 목록이면 그대로 보낸다(웹이 그 카메라의 박스를 모두 지움).
- 구독자는 "카메라 → 최신 값" 사전 하나만 가지므로 느린 구독자는 중간 값을 건너뛸 뿐 쌓이지 않는다.
- id·Last-Event-ID 재전송은 없다. 연결 직후에는 카메라별 마지막 값을 한 번 보낸다.
- 엔진이 offline이 되면 그 카메라의 마지막 값을 objects 빈 목록으로 바꿔 보낸다. 꺼진 카메라의
  예전 박스가 지금 연결된 화면과 새로 연결한 화면에 남지 않게 한다.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from typing import Any

from app.ingest.service import CameraStatusSaved
from app.mqtt.schemas import DetectionsMessage

log = logging.getLogger(__name__)


def to_live(msg: DetectionsMessage) -> dict[str, Any]:
    objects = []
    for obj in msg.objects:
        if isinstance(obj, dict):
            objects.append({"track_id": obj.get("track_id"), "bbox": obj.get("bbox")})
    return {"camera_id": msg.camera_id, "ts": msg.ts, "objects": objects}


class LiveSubscription:
    def __init__(self, camera_ids: Iterable[str] | None) -> None:
        self.camera_ids = frozenset(camera_ids) if camera_ids else None
        self._pending: dict[str, dict[str, Any]] = {}
        self._ready = asyncio.Event()
        self.closed = False

    def wants(self, camera_id: str) -> bool:
        return self.camera_ids is None or camera_id in self.camera_ids

    def put(self, data: dict[str, Any]) -> None:
        if self.closed or not self.wants(data["camera_id"]):
            return
        self._pending[data["camera_id"]] = data
        self._ready.set()

    def close(self) -> None:
        self.closed = True
        self._ready.set()

    async def next_batch(self) -> list[dict[str, Any]] | None:
        """보낼 카메라별 최신 값들. 닫히면 None."""
        await self._ready.wait()
        if self.closed:
            return None
        self._ready.clear()
        batch = list(self._pending.values())
        self._pending.clear()
        return batch


class LiveDetections:
    def __init__(self, interval_ms: int = 200) -> None:
        self.interval = interval_ms / 1000
        self._latest: dict[str, dict[str, Any]] = {}
        self._dirty: set[str] = set()
        self._subs: set[LiveSubscription] = set()

    @property
    def subscriber_count(self) -> int:
        return len(self._subs)

    def on_detection(self, msg: DetectionsMessage) -> None:
        """Ingestor.detection_hooks에 붙는다. 최신 값만 덮어쓴다."""
        self._latest[msg.camera_id] = to_live(msg)
        self._dirty.add(msg.camera_id)

    async def on_status_saved(self, saved: CameraStatusSaved) -> None:
        """Ingestor.status_hooks에 붙는다. offline이면 그 카메라의 박스를 지운다(objects 빈 목록).

        ts는 마지막으로 받은 검출 ts를 그대로 쓴다. 받은 검출이 없거나 이미 비어 있으면 보내지 않는다.
        """
        if saved.engine_status.get("state") != "offline":
            return
        last = self._latest.get(saved.camera_id)
        if last is None or not last["objects"]:
            return
        self._latest[saved.camera_id] = {"camera_id": saved.camera_id, "ts": last["ts"], "objects": []}
        self._dirty.add(saved.camera_id)

    def tick(self) -> None:
        """그 사이 바뀐 카메라의 최신 값을 구독자에게 넘긴다."""
        if not self._dirty:
            return
        values = [self._latest[c] for c in self._dirty]
        self._dirty.clear()
        for sub in self._subs:
            for data in values:
                sub.put(data)

    async def run_ticker(self) -> None:
        while True:
            await asyncio.sleep(self.interval)
            self.tick()

    def subscribe(self, camera_ids: Iterable[str] | None = None) -> LiveSubscription:
        sub = LiveSubscription(camera_ids)
        for data in self._latest.values():
            sub.put(data)
        self._subs.add(sub)
        return sub

    def unsubscribe(self, sub: LiveSubscription) -> None:
        self._subs.discard(sub)

    def close_all(self) -> None:
        for sub in list(self._subs):
            sub.close()
        self._subs.clear()
