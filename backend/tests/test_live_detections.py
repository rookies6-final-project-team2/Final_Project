"""S-02 실시간 검출 테스트 (DB 불필요). 기준: API 설계서 v0.7 보완 4.1."""

import asyncio
import json
from pathlib import Path

from app.api.stream import live_events
from app.mqtt.schemas import DetectionsMessage
from app.realtime.live import LiveDetections

SAMPLE = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples" / "detections.json"


def det(camera_id="cam1", ts=1795445017123, objects=None) -> DetectionsMessage:
    d = json.loads(SAMPLE.read_text(encoding="utf-8"))
    d.update(camera_id=camera_id, ts=ts)
    if objects is not None:
        d["objects"] = objects
    return DetectionsMessage.model_validate(d)


def test_only_latest_value_without_conf_is_sent():
    async def main():
        live = LiveDetections()
        sub = live.subscribe()
        live.on_detection(det(ts=1))
        live.on_detection(det(ts=2))
        live.tick()
        (data,) = await sub.next_batch()
        assert data == {
            "camera_id": "cam1",
            "ts": 2,
            "objects": [{"track_id": 7, "bbox": [0.4123, 0.3011, 0.4987, 0.882]}],
        }

    asyncio.run(main())


def test_empty_objects_are_sent_and_unchanged_cameras_are_not():
    async def main():
        live = LiveDetections()
        sub = live.subscribe()
        live.on_detection(det(objects=[]))
        live.tick()
        assert (await sub.next_batch())[0]["objects"] == []
        live.tick()  # 바뀐 것 없음
        assert not sub._ready.is_set()

    asyncio.run(main())


def test_camera_filter_and_latest_on_connect():
    async def main():
        live = LiveDetections()
        live.on_detection(det("cam1", ts=1))
        live.on_detection(det("cam2", ts=2))
        live.tick()
        sub = live.subscribe(["cam2"])  # 연결 직후 카메라별 마지막 값
        assert [d["camera_id"] for d in await sub.next_batch()] == ["cam2"]
        live.on_detection(det("cam1", ts=3))
        live.on_detection(det("cam2", ts=4))
        live.tick()
        assert [(d["camera_id"], d["ts"]) for d in await sub.next_batch()] == [("cam2", 4)]

    asyncio.run(main())


def test_live_stream_format_and_close():
    async def main():
        live = LiveDetections()
        live.on_detection(det(objects=[]))
        live.tick()
        gen = live_events(live, [])
        ev = await gen.__anext__()
        assert ev.encode() == b'event: detections\ndata: {"camera_id":"cam1","ts":1795445017123,"objects":[]}\n\n'
        live.close_all()
        try:
            await gen.__anext__()
            raise AssertionError("스트림이 끝나야 함")
        except StopAsyncIteration:
            pass
        assert live.subscriber_count == 0

    asyncio.run(main())
