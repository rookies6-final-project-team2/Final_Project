"""S-01 SSE 허브 테스트 (DB 불필요). 기준: API 설계서 v0.7 보완 4장.

훅 호출 → 구독자 수신, id 증가, Last-Event-ID 재전송, camera_id 필터, 느린 구독자 끊기,
camera.status 버퍼 규칙(받을 때마다 전송, state가 바뀐 것만 버퍼), SSE 형식을 확인한다.
"""

import asyncio

from app.api.stream import hub_events, ping_event, to_sse
from app.ingest.events import EventSaved, SaveResult
from app.ingest.service import CameraStatusSaved
from app.realtime.hub import SseHub


def saved(result=SaveResult.CREATED, camera_id="cam1", event_id="e1", **kw) -> EventSaved:
    values = dict(
        event_id=event_id,
        camera_id=camera_id,
        result=result,
        updated_at=1795445017300,
        type="intrusion",
        track_id=7,
        started_at=1795445017123,
        priority="NORMAL",
        review_status="WAITING",
    )
    values.update(kw)
    return EventSaved(**values)


def status(camera_id="cam1", state="online", last_frame_ts=1795445019987) -> CameraStatusSaved:
    return CameraStatusSaved(camera_id, {"state": state, "last_frame_ts": last_frame_ts, "ts": 1})


def drain(sub) -> list:
    out = []
    while not sub._queue.empty():
        out.append(sub._queue.get_nowait())
    return out


def test_event_created_and_updated_data():
    async def main():
        hub = SseHub(first_id=100)
        _, sub = hub.subscribe(None)
        await hub.on_event_saved(saved())
        await hub.on_event_saved(saved(SaveResult.UPDATED, updated_at=1795445018900, priority="LOW"))
        created, updated = drain(sub)
        assert (created.event, created.id) == ("event.created", 100)
        assert created.data == {
            "event_id": "e1",
            "camera_id": "cam1",
            "type": "intrusion",
            "track_id": 7,
            "started_at": 1795445017123,
            "updated_at": 1795445017300,
            "priority": "NORMAL",
            "review_status": "WAITING",
        }
        assert (updated.event, updated.id) == ("event.updated", 101)
        assert updated.data == {"event_id": "e1", "updated_at": 1795445018900, "priority": "LOW"}

    asyncio.run(main())


def test_id_starts_from_boot_time_and_increases():
    hub = SseHub()
    a = hub.publish("event.updated", {}, "cam1")
    b = hub.publish("event.updated", {}, "cam1")
    assert a.id > 1_700_000_000_000  # epoch ms에서 시작
    assert b.id == a.id + 1


def test_replay_after_last_event_id():
    hub = SseHub(first_id=1)
    for i in range(5):
        hub.publish("event.updated", {"i": i}, "cam1")
    replay, _ = hub.subscribe("2")
    assert [m.id for m in replay] == [3, 4, 5]
    assert hub.subscribe("5")[0] == []
    assert hub.subscribe("99")[0] == []  # 아직 없는 id


def test_no_replay_when_out_of_buffer_or_invalid():
    hub = SseHub(first_id=1, buffer_size=3)
    for i in range(6):
        hub.publish("event.updated", {"i": i}, "cam1")
    # 버퍼에는 4·5·6만 남음
    assert [m.id for m in hub.subscribe("3")[0]] == [4, 5, 6]
    assert hub.subscribe("2")[0] == []  # 5가 빠짐 → 버퍼 밖
    assert hub.subscribe("abc")[0] == []
    assert hub.subscribe(None)[0] == []


def test_camera_filter_applies_to_live_and_replay():
    hub = SseHub(first_id=1)
    hub.publish("event.updated", {}, "cam1")
    hub.publish("event.updated", {}, "cam2")
    replay, sub = hub.subscribe("0", ["cam2"])
    assert [m.camera_id for m in replay] == ["cam2"]
    hub.publish("event.updated", {}, "cam1")
    hub.publish("event.updated", {}, "cam2")
    assert [m.camera_id for m in drain(sub)] == ["cam2"]


def test_slow_subscriber_is_dropped_alone():
    async def main():
        hub = SseHub(first_id=1, queue_size=3)
        _, slow = hub.subscribe(None)
        _, fast = hub.subscribe(None)
        for i in range(3):
            hub.publish("event.updated", {"i": i}, "cam1")
            assert await fast.next() is not None
        hub.publish("event.updated", {"i": 3}, "cam1")  # slow 큐가 넘침
        assert slow.closed and not fast.closed
        assert await slow.next() is None  # 스트림 끝
        assert hub.subscriber_count == 1
        assert (await fast.next()).data == {"i": 3}

    asyncio.run(main())


def test_camera_status_sent_every_time_but_buffered_on_change():
    async def main():
        hub = SseHub(first_id=1)
        _, sub = hub.subscribe(None)
        await hub.on_status_saved(status(state="online"))  # 기동 후 첫 status → 버퍼
        await hub.on_status_saved(status(state="online", last_frame_ts=2))  # 같은 state → 전송만
        await hub.on_status_saved(status(state="offline", last_frame_ts=None))  # 바뀜 → 버퍼
        await hub.on_status_saved(status(camera_id="cam2", state="online"))  # 다른 카메라 첫 status
        got = drain(sub)
        assert [m.event for m in got] == ["camera.status"] * 4
        assert [m.id for m in got] == [1, None, 2, 3]
        assert got[1].data == {"camera_id": "cam1", "status": "online", "last_frame_ts": 2}
        assert got[2].data == {"camera_id": "cam1", "status": "offline", "last_frame_ts": None}
        # 재전송에는 state가 바뀐 것만
        assert [m.id for m in hub.subscribe("0")[0]] == [1, 2, 3]

    asyncio.run(main())


def test_sse_wire_format():
    hub = SseHub(first_id=7)
    msg = hub.publish("event.updated", {"event_id": "e1", "updated_at": 1, "priority": "NORMAL"}, "cam1")
    assert to_sse(msg).encode() == (
        b'id: 7\nevent: event.updated\ndata: {"event_id":"e1","updated_at":1,"priority":"NORMAL"}\n\n'
    )
    transient = hub.publish("camera.status", {"camera_id": "cam1"}, "cam1", buffered=False)
    assert to_sse(transient).encode() == b'event: camera.status\ndata: {"camera_id":"cam1"}\n\n'
    assert ping_event().encode() == b"event: ping\ndata: {}\n\n"


def test_stream_generator_replays_then_follows_and_unsubscribes():
    async def main():
        hub = SseHub(first_id=1)
        hub.publish("event.updated", {"n": 1}, "cam1")
        hub.publish("event.updated", {"n": 2}, "cam1")
        gen = hub_events(hub, "1", [])
        first = await gen.__anext__()
        assert first.id == "2"
        nxt = asyncio.ensure_future(gen.__anext__())
        await asyncio.sleep(0)
        await hub.on_event_saved(saved(event_id="e9"))
        ev = await nxt
        assert (ev.event, ev.id) == ("event.created", "3")
        assert hub.subscriber_count == 1
        hub.close_all()
        try:
            await gen.__anext__()
            raise AssertionError("스트림이 끝나야 함")
        except StopAsyncIteration:
            pass
        assert hub.subscriber_count == 0

    asyncio.run(main())
