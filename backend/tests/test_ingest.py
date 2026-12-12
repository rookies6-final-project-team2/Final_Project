"""MQTT 메시지 저장 테스트 (WBS 3.14).

마이그레이션을 적용한 DB가 필요하다. DATABASE_URL이 없으면 건너뛴다.
저장 로직이 트랜잭션을 직접 커밋하므로, 테스트마다 임시 카메라(t-xxxxxxxx)를 만들고
끝나면 그 카메라의 행을 모두 지운다. 다른 데이터는 건드리지 않는다.
"""

import asyncio
import json
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import RetentionSettings
from app.db.models import Camera, DetectionFrame, Event
from app.ingest.cleanup import cleanup_once
from app.ingest.events import SaveResult
from app.ingest.service import Ingestor

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples"

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL 없음")


def sample(name: str, camera_id: str, **overrides) -> dict:
    d = json.loads((SAMPLES / name).read_text(encoding="utf-8"))
    d["camera_id"] = camera_id
    d.update(overrides)
    return d


class Ctx:
    """테스트 하나의 카메라·Ingestor·조회 도우미."""

    def __init__(self, engine, camera_id: str):
        self.engine = engine
        self.cam = camera_id
        self.ing = Ingestor(engine, retry_interval=0.1)
        self.saved = []
        self.statuses = []

        async def on_event(s):
            self.saved.append(s)

        async def on_status(s):
            self.statuses.append(s)

        self.ing.event_hooks.append(on_event)
        self.ing.status_hooks.append(on_status)

    async def send(self, kind: str, msg: dict, topic_camera: str | None = None, recv_ms: int | None = None):
        topic = f"cctv/{topic_camera or self.cam}/{kind}"
        return await self.ing.handle(topic, json.dumps(msg).encode(), recv_ms=recv_ms)

    async def events(self) -> list[Event]:
        async with self.engine.connect() as conn:
            rows = await conn.execute(select(Event).where(Event.camera_id == self.cam))
            return list(rows)

    async def event(self, event_id: str) -> Event:
        async with self.engine.connect() as conn:
            return (await conn.execute(select(Event).where(Event.event_id == uuid.UUID(event_id)))).one()

    async def frames(self) -> list:
        async with self.engine.connect() as conn:
            q = select(DetectionFrame).where(DetectionFrame.camera_id == self.cam)
            return list(await conn.execute(q))

    async def engine_status(self):
        async with self.engine.connect() as conn:
            q = select(Camera.engine_status).where(Camera.camera_id == self.cam)
            return (await conn.execute(q)).scalar_one()


def run(fn):
    """임시 카메라를 만들고 fn(ctx)를 실행한 뒤 그 카메라의 행을 모두 지운다."""

    async def main():
        engine = create_async_engine(os.environ["DATABASE_URL"])
        cam = f"t-{uuid.uuid4().hex[:8]}"
        try:
            async with engine.begin() as conn:
                await conn.execute(
                    Camera.__table__.insert().values(
                        camera_id=cam, name="테스트", site="테스트", is_ir=False, stream_path=cam
                    )
                )
            ctx = Ctx(engine, cam)
            await ctx.ing.load_cameras()
            await fn(ctx)
        finally:
            async with engine.begin() as conn:
                await conn.execute(delete(Event).where(Event.camera_id == cam))
                await conn.execute(delete(DetectionFrame).where(DetectionFrame.camera_id == cam))
                await conn.execute(delete(Camera).where(Camera.camera_id == cam))
            await engine.dispose()

    asyncio.run(main())


def new_id() -> str:
    return str(uuid.uuid4())


# ---------- events ----------


def test_intrusion_twice_is_stored_once():
    """publish_samples.ps1 -Scenario intrusion 두 번과 같은 순서: seq 0·1·4가 두 번 옴."""

    async def fn(c: Ctx):
        eid = new_id()
        results = []
        for _ in range(2):
            for name in ("event_start.json", "event_update.json", "event_end.json"):
                results.append(await c.send("events", sample(name, c.cam, event_id=eid)))
        assert results == ["created", "updated", "updated", "ignored", "ignored", "ignored"]

        (ev,) = await c.events()
        end = sample("event_end.json", c.cam)
        start = sample("event_start.json", c.cam)
        assert ev.last_seq == 4
        assert ev.state == "end"
        assert ev.ended_at == end["ended_at"]
        assert ev.end_reason == "condition_cleared"
        assert ev.last_event_ts == end["ts"]
        assert ev.entered_at == start["entered_at"]
        assert ev.rule == start["rule"]
        assert ev.quick_status == "PENDING"
        assert ev.clip_status is None  # 침입
        assert ev.priority == "NORMAL"
        assert ev.vlm_input == {
            "snapshot": start["snapshot"],
            "bbox": start["bbox"],
            "frame_objects": start["frame_objects"],
        }
        assert [s.result for s in c.saved] == [SaveResult.CREATED, SaveResult.UPDATED, SaveResult.UPDATED]

    run(fn)


def test_out_of_order_and_missing_start():
    """end(4)가 먼저 오면 이벤트를 만들고, 늦게 온 start(0)·update(1)는 무시한다."""

    async def fn(c: Ctx):
        eid = new_id()
        assert await c.send("events", sample("event_end.json", c.cam, event_id=eid)) == "created"
        assert await c.send("events", sample("event_start.json", c.cam, event_id=eid)) == "ignored"
        assert await c.send("events", sample("event_update.json", c.cam, event_id=eid)) == "ignored"

        ev = await c.event(eid)
        assert (ev.state, ev.last_seq) == ("end", 4)
        assert ev.quick_status == "SKIPPED"  # start 없이 생성
        assert ev.vlm_input is None

    run(fn)


def test_update_without_start_creates_event():
    async def fn(c: Ctx):
        eid = new_id()
        assert await c.send("events", sample("event_update.json", c.cam, event_id=eid)) == "created"
        ev = await c.event(eid)
        assert (ev.state, ev.last_seq, ev.quick_status, ev.vlm_input) == ("update", 1, "SKIPPED", None)

    run(fn)


def test_start_without_snapshot_is_skipped():
    async def fn(c: Ctx):
        eid = new_id()
        await c.send("events", sample("event_start.json", c.cam, event_id=eid, snapshot=None))
        ev = await c.event(eid)
        assert ev.quick_status == "SKIPPED"
        assert ev.vlm_input["snapshot"] is None

    run(fn)


def test_late_update_after_end_is_ignored():
    """이미 end인 이벤트에는 더 큰 seq라도 start·update를 반영하지 않는다."""

    async def fn(c: Ctx):
        eid = new_id()
        await c.send("events", sample("event_start.json", c.cam, event_id=eid))
        await c.send("events", sample("event_end.json", c.cam, event_id=eid))
        late = sample("event_update.json", c.cam, event_id=eid, seq=5)
        assert await c.send("events", late) == "ignored"
        ev = await c.event(eid)
        assert (ev.state, ev.last_seq) == ("end", 4)

    run(fn)


@pytest.mark.parametrize(
    ("name", "clip_status"),
    [("event_loitering_start.json", "PENDING"), ("event_fall_start.json", "PENDING"), ("event_start.json", None)],
)
def test_clip_status_initial_value(name, clip_status):
    async def fn(c: Ctx):
        eid = new_id()
        await c.send("events", sample(name, c.cam, event_id=eid))
        assert (await c.event(eid)).clip_status == clip_status

    run(fn)


def test_unknown_enum_is_stored_without_hook():
    async def fn(c: Ctx):
        eid = new_id()
        msg = sample("event_end.json", c.cam, event_id=eid, type="crowd", end_reason="new_reason")
        assert await c.send("events", msg) == "created"
        ev = await c.event(eid)
        assert (ev.type, ev.end_reason, ev.clip_status) == ("crowd", "new_reason", None)
        assert c.saved == []  # 후속 처리(SSE 등) 건너뜀

    run(fn)


def test_other_major_version_is_dropped():
    async def fn(c: Ctx):
        msg = sample("event_start.json", c.cam, event_id=new_id(), schema_version="2.0")
        assert await c.send("events", msg) == "invalid"
        assert await c.events() == []

    run(fn)


def test_topic_and_payload_camera_mismatch_is_dropped():
    async def fn(c: Ctx):
        msg = sample("event_start.json", c.cam, event_id=new_id())
        assert await c.send("events", msg, topic_camera="cam-other") == "camera_mismatch"
        assert await c.events() == []

    run(fn)


def test_unregistered_camera_is_dropped():
    async def fn(c: Ctx):
        msg = sample("event_start.json", "t-unregistered", event_id=new_id())
        assert await c.send("events", msg, topic_camera="t-unregistered") == "unregistered_camera"
        det = sample("detections.json", "t-unregistered")
        assert await c.send("detections", det, topic_camera="t-unregistered") == "unregistered_camera"

    run(fn)


# ---------- status · engine_offline ----------


def test_offline_closes_open_events_with_last_detection_ts():
    """ended_at = max(마지막 detections ts, 이벤트 last_event_ts). 이후 실제 end가 오면 덮어쓴다."""

    async def fn(c: Ctx):
        start = sample("event_start.json", c.cam, event_id=new_id())
        early = sample("event_start.json", c.cam, event_id=new_id(), ts=start["ts"] + 9000)
        await c.send("events", start)
        await c.send("events", early)
        det_ts = start["ts"] + 5000  # start보다 늦고 early보다 이름
        await c.send("detections", sample("detections.json", c.cam, ts=det_ts))

        lwt = sample("status_offline.json", c.cam)
        assert await c.send("status", lwt, recv_ms=1795445099999) == "status_saved"

        a = await c.event(start["event_id"])
        b = await c.event(early["event_id"])
        assert (a.state, a.end_reason, a.ended_at, a.last_seq) == ("end", "engine_offline", det_ts, 0)
        assert (b.state, b.end_reason, b.ended_at) == ("end", "engine_offline", early["ts"])

        status = await c.engine_status()
        assert status["state"] == "offline"
        assert status["ts"] == 1795445099999  # LWT ts null → 받은 시각

        # 엔진이 살아 있다가 다시 붙어 실제 end를 보냄 → 엔진 값으로 덮어씀
        real_end = sample("event_end.json", c.cam, event_id=start["event_id"])
        assert await c.send("events", real_end) == "updated"
        a = await c.event(start["event_id"])
        assert (a.end_reason, a.ended_at, a.last_seq) == ("condition_cleared", real_end["ended_at"], 4)

    run(fn)


def test_offline_without_detections_uses_last_event_ts():
    async def fn(c: Ctx):
        upd = sample("event_update.json", c.cam, event_id=new_id())
        await c.send("events", upd)
        await c.send("status", sample("status_offline.json", c.cam))
        ev = await c.event(upd["event_id"])
        assert (ev.end_reason, ev.ended_at) == ("engine_offline", upd["ts"])

    run(fn)


def test_offline_does_not_touch_ended_events():
    async def fn(c: Ctx):
        eid = new_id()
        await c.send("events", sample("event_end.json", c.cam, event_id=eid))
        await c.send("status", sample("status_offline.json", c.cam))
        assert (await c.event(eid)).end_reason == "condition_cleared"

    run(fn)


def test_online_status_is_saved():
    async def fn(c: Ctx):
        online = sample("status_online.json", c.cam, extra_field="x")
        assert await c.send("status", online) == "status_saved"
        status = await c.engine_status()
        assert status["state"] == "online"
        assert status["ts"] == online["ts"]
        assert "extra_field" not in status
        assert [s.camera_id for s in c.statuses] == [c.cam]

    run(fn)


# ---------- 저장 후 훅 (3.15 SSE) ----------


def test_event_hook_values_for_sse():
    """event.created·event.updated data에 쓰는 값이 훅으로 넘어온다(API 설계서 4장)."""

    async def fn(c: Ctx):
        eid = new_id()
        start = sample("event_start.json", c.cam, event_id=eid)
        await c.send("events", start)
        await c.send("events", sample("event_update.json", c.cam, event_id=eid))
        created, updated = c.saved
        assert created.result is SaveResult.CREATED
        assert (created.event_id, created.camera_id) == (eid, c.cam)
        assert (created.type, created.track_id, created.started_at) == (
            start["type"], start["track_id"], start["started_at"],
        )  # fmt: skip
        assert (created.priority, created.review_status) == ("NORMAL", "WAITING")
        assert updated.result is SaveResult.UPDATED
        assert updated.updated_at >= created.updated_at
        ev = await c.event(eid)
        assert updated.updated_at == ev.updated_at

    run(fn)


def test_hooks_are_called_after_commit():
    """훅 안에서 다른 연결로 조회해도 방금 저장한 값이 보여야 한다(커밋 뒤 호출)."""

    async def fn(c: Ctx):
        seen = []

        async def check_event(saved):
            async with c.engine.connect() as conn:
                q = select(Event.last_seq, Event.state).where(Event.event_id == uuid.UUID(saved.event_id))
                seen.append(("event", saved.result, tuple((await conn.execute(q)).one())))

        async def check_status(saved):
            async with c.engine.connect() as conn:
                q = select(Camera.engine_status).where(Camera.camera_id == saved.camera_id)
                seen.append(("status", (await conn.execute(q)).scalar_one()["state"]))

        c.ing.event_hooks.insert(0, check_event)
        c.ing.status_hooks.insert(0, check_status)
        eid = new_id()
        await c.send("events", sample("event_start.json", c.cam, event_id=eid))
        await c.send("events", sample("event_update.json", c.cam, event_id=eid))
        await c.send("status", sample("status_online.json", c.cam))
        await c.send("status", sample("status_offline.json", c.cam))
        assert seen == [
            ("event", SaveResult.CREATED, (0, "start")),
            ("event", SaveResult.UPDATED, (1, "update")),
            ("status", "online"),
            ("event", SaveResult.UPDATED, (1, "end")),  # engine_offline 종료도 커밋 뒤
            ("status", "offline"),
        ]

    run(fn)


def test_offline_close_hook_has_priority():
    async def fn(c: Ctx):
        eid = new_id()
        await c.send("events", sample("event_start.json", c.cam, event_id=eid))
        c.saved.clear()
        await c.send("status", sample("status_offline.json", c.cam))
        (closed,) = c.saved
        assert (closed.event_id, closed.result, closed.priority) == (eid, SaveResult.UPDATED, "NORMAL")

    run(fn)


def test_detection_hook_called_with_message():
    async def fn(c: Ctx):
        got = []
        c.ing.detection_hooks.append(got.append)
        await c.send("detections", sample("detections.json", c.cam))
        assert [m.camera_id for m in got] == [c.cam]

    run(fn)


# ---------- detections ----------


def test_detections_are_buffered_and_flushed_once():
    async def fn(c: Ctx):
        det = sample("detections.json", c.cam)
        empty = sample("detections.json", c.cam, frame_seq=det["frame_seq"] + 1, objects=[])
        assert await c.send("detections", det) == "buffered"
        await c.send("detections", det)  # 같은 프레임 중복
        await c.send("detections", empty)
        assert await c.ing.flush() == 2
        frames = sorted(await c.frames(), key=lambda f: f.frame_seq)
        assert [f.frame_seq for f in frames] == [det["frame_seq"], det["frame_seq"] + 1]
        assert frames[0].objects == det["objects"]
        assert frames[1].objects == []
        assert c.ing.last_detection_ts[c.cam] == det["ts"]

    run(fn)


def test_cleanup_deletes_expired_frames_up_to_limit():
    async def fn(c: Ctx):
        base = sample("detections.json", c.cam)
        for i, recv_ts in enumerate([1000, 2000, 3000, 9_000_000]):
            await c.send("detections", base | {"frame_seq": i, "recv_ts": recv_ts})
        await c.ing.flush()

        settings = RetentionSettings(retention_hours=1, interval_sec=600, batch_limit=2)
        now = 3_600_000 + 3500  # cutoff = 3500 → recv_ts 1000·2000·3000 이 대상
        assert await cleanup_once(c.engine, settings, now=now) == 2  # 상한
        assert await cleanup_once(c.engine, settings, now=now) == 1  # 다음 주기
        assert [f.recv_ts for f in await c.frames()] == [9_000_000]

    run(fn)
