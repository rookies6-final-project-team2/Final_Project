"""E-01 GET /api/v1/events·E-02 GET /api/v1/events/{event_id}·C-01 GET /api/v1/cameras 테스트
(API 설계서 v0.7 보완 2.3·5장·7.1·7.2).

마이그레이션을 적용한 DB가 필요하다. DATABASE_URL이 없으면 건너뛴다.
테스트마다 임시 카메라(t-xxxxxxxx)와 그 카메라의 이벤트만 만들고, 조회는 항상 그 camera_id로
거른다. 끝나면 만든 행을 모두 지운다. 다른 데이터는 건드리지 않는다.
"""

import asyncio
import os
import uuid

import httpx
import pytest
from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import create_async_engine

from app.clock import now_ms
from app.db.models import Camera, Dispatch, Event, Operator
from app.main import app
from app.mock_events import DETAILS
from app.playback.client import PlaybackError
from app.playback.ranges import Span
from app.playback.service import RETENTION_MS
from app.roi_defaults import default_roi_config

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL 없음")

T0 = 1_900_000_000_000  # 다른 데이터와 겹치지 않는 시각대

FIELDS = {
    "event_id", "camera_id", "camera_name", "type", "roi_id", "track_id", "state", "started_at",
    "ended_at", "updated_at", "priority", "quick_status", "clip_status", "review_status",
    "reviewed_at", "dispatch_id", "dispatch_status", "dispatch_needed", "operator_label", "summary",
}  # fmt: skip


def eid(n: int) -> str:
    """정렬 순서를 알 수 있는 event_id (n이 클수록 큼)."""
    return f"00000000-0000-4000-8000-{n:012d}"


class Ctx:
    def __init__(self, engine, cam: str):
        self.engine = engine
        self.cam = cam
        self.user = f"u-{uuid.uuid4()}"
        self.dispatches: list[str] = []
        self.client: httpx.AsyncClient | None = None

    async def add_event(self, n: int, started_at: int, **kw) -> str:
        values = dict(
            event_id=uuid.UUID(eid(n)),
            camera_id=self.cam,
            track_id=n,
            roi_id="roi-full",
            type="intrusion",
            state="start",
            last_seq=0,
            entered_at=started_at,
            started_at=started_at,
            last_event_ts=started_at,
            rule={},
            quick_status="PENDING",
            updated_at=started_at,
        )
        values.update(kw)
        async with self.engine.begin() as conn:
            await conn.execute(Event.__table__.insert().values(**values))
        return eid(n)

    async def add_dispatch(self, status: str = "SENT") -> str:
        dispatch_id = str(uuid.uuid4())
        async with self.engine.begin() as conn:
            if not self.dispatches:
                await conn.execute(
                    Operator.__table__.insert().values(
                        user_id=self.user, login_id=self.user, name="테스트", role="OPERATOR", password_hash="x"
                    )
                )
            await conn.execute(
                Dispatch.__table__.insert().values(
                    dispatch_id=dispatch_id, reviewed_by=self.user, reviewed_at=T0,
                    dispatch_status=status, updated_at=T0,
                )  # fmt: skip
            )
        self.dispatches.append(dispatch_id)
        return dispatch_id

    async def get(self, path: str, **params) -> httpx.Response:
        assert self.client is not None
        return await self.client.get(path, params=params)

    async def events(self, **params) -> dict:
        params.setdefault("camera_id", self.cam)
        res = await self.get("/api/v1/events", **params)
        assert res.status_code == 200, res.text
        return res.json()

    async def ids(self, **params) -> list[str]:
        return [i["event_id"] for i in (await self.events(**params))["items"]]

    async def walk(self, **params) -> list[str]:
        """size=1로 커서를 따라가며 전부 모은다."""
        out, cursor = [], None
        for _ in range(50):
            if cursor:
                params["cursor"] = cursor
            body = await self.events(size=1, **params)
            out += [i["event_id"] for i in body["items"]]
            cursor = body["next_cursor"]
            if cursor is None:
                return out
        raise AssertionError("커서가 끝나지 않음")


class FakePlayback:
    """재생 시작을 0으로 본 구간을 반환한다. 구간을 주지 않으면 호출 자체가 실패다."""

    def __init__(self, result=None):
        self.result = result
        self.calls: list[tuple[str, str, Span]] = []

    async def recordings(self, camera_id, stream_path, window):
        assert self.result is not None, "Playback을 호출하면 안 된다"
        assert app.state.engine.pool.checkedout() == 0, "DB 연결을 잡은 채 Playback을 호출했다"
        self.calls.append((camera_id, stream_path, window))
        if isinstance(self.result, Exception):
            raise self.result
        return [Span(window.start_at + a, window.start_at + b) for a, b in self.result]


def run(fn, engine_status=None, playback=None, stream_path=None):
    async def main():
        engine = create_async_engine(os.environ["DATABASE_URL"])
        cam = f"t-{uuid.uuid4().hex[:8]}"
        ctx = Ctx(engine, cam)
        try:
            async with engine.begin() as conn:
                await conn.execute(
                    Camera.__table__.insert().values(
                        camera_id=cam, name="테스트 카메라", site="테스트", is_ir=False,
                        stream_path=stream_path or cam, engine_status=engine_status,
                    )  # fmt: skip
                )
            app.state.engine = engine
            app.state.playback = playback or FakePlayback()
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                ctx.client = client
                await fn(ctx)
        finally:
            async with engine.begin() as conn:
                await conn.execute(delete(Event).where(Event.camera_id == cam))
                for d in ctx.dispatches:
                    await conn.execute(delete(Dispatch).where(Dispatch.dispatch_id == d))
                await conn.execute(delete(Operator).where(Operator.user_id == ctx.user))
                await conn.execute(delete(Camera).where(Camera.camera_id == cam))
            await engine.dispose()

    asyncio.run(main())


# ---------- 응답 항목 ----------


def test_item_fields_and_computed_values():
    async def fn(c: Ctx):
        d = await c.add_dispatch("SENT")
        waiting = await c.add_event(1, T0 + 1)
        rejected = await c.add_event(
            2, T0 + 2, reviewed_at=T0 + 50, type="fall", clip_status="DONE",
            clip_result={"summary": "구간 요약", "dispatch_needed": False},
            quick_status="PERSON", quick_result={"summary": "즉시 요약", "is_person": True},
            operator_label="PERSON",
        )  # fmt: skip
        dispatched = await c.add_event(
            3, T0 + 3, reviewed_at=T0 + 60, dispatch_id=d, type="loitering", clip_status="DONE",
            clip_result={"summary": None, "dispatch_needed": True},
            quick_result={"summary": "즉시 요약만"},
            operator_label="FALSE_POSITIVE", false_positive_type="object",
            state="end", ended_at=T0 + 9, priority="LOW",
        )  # fmt: skip
        body = await c.events()
        assert set(body) == {"items", "next_cursor"}  # include_total 없으면 total_count 없음
        items = {i["event_id"]: i for i in body["items"]}
        for item in items.values():
            assert set(item) == FIELDS
            assert item["camera_name"] == "테스트 카메라"

        w = items[waiting]
        assert (w["review_status"], w["reviewed_at"], w["dispatch_id"], w["dispatch_status"]) == (
            "WAITING", None, None, None,
        )  # fmt: skip
        assert (w["summary"], w["dispatch_needed"], w["operator_label"]) == (None, None, None)
        assert (w["quick_status"], w["clip_status"], w["priority"]) == ("PENDING", None, "NORMAL")

        r = items[rejected]
        assert (r["review_status"], r["reviewed_at"], r["dispatch_status"]) == ("REJECTED", T0 + 50, None)
        assert (r["summary"], r["dispatch_needed"], r["operator_label"]) == ("구간 요약", False, "PERSON")

        x = items[dispatched]
        assert (x["review_status"], x["dispatch_id"], x["dispatch_status"]) == ("DISPATCHED", d, "SENT")
        assert (x["summary"], x["dispatch_needed"]) == ("즉시 요약만", True)
        assert (x["state"], x["ended_at"], x["priority"]) == ("end", T0 + 9, "LOW")

    run(fn)


# ---------- 필터 ----------


def test_filters_or_within_key_and_across_keys():
    async def fn(c: Ctx):
        d = await c.add_dispatch()
        a = await c.add_event(1, T0 + 1)  # WAITING intrusion NORMAL open, 라벨 없음
        b = await c.add_event(2, T0 + 2, reviewed_at=T0, type="fall", clip_status="PENDING",
                              operator_label="PERSON")  # fmt: skip
        e = await c.add_event(3, T0 + 3, reviewed_at=T0, dispatch_id=d, type="loitering",
                              clip_status="DONE", priority="LOW", ended_at=T0 + 4, state="end")  # fmt: skip

        assert set(await c.ids(review_status="WAITING")) == {a}
        assert set(await c.ids(review_status=["REJECTED", "DISPATCHED"])) == {b, e}
        assert set(await c.ids(type=["intrusion", "fall"])) == {a, b}
        assert set(await c.ids(type=["intrusion", "fall"], label="none")) == {a}
        assert set(await c.ids(label="none")) == {a, e}
        assert set(await c.ids(label=["PERSON", "none"])) == {a, b, e}
        assert set(await c.ids(label="FALSE_POSITIVE")) == set()
        assert set(await c.ids(priority="LOW")) == {e}
        assert set(await c.ids(priority=["LOW", "NORMAL"])) == {a, b, e}
        assert set(await c.ids(state="open")) == {a, b}
        assert set(await c.ids(state="closed")) == {e}
        assert set(await c.ids(clip_status=["PENDING", "DONE"])) == {b, e}
        # from·to는 양 끝 포함
        assert set(await c.ids(**{"from": T0 + 2, "to": T0 + 3})) == {b, e}
        assert set(await c.ids(**{"from": T0 + 4})) == set()
        # 다른 카메라는 섞이지 않음
        assert await c.ids(camera_id="t-none") == []
        assert set(await c.ids(camera_id=["t-none", c.cam])) == {a, b, e}

    run(fn)


# ---------- 정렬·커서 ----------


def test_sorts_with_ties_and_cursor_walk():
    async def fn(c: Ctx):
        # 같은 밀리초 3건(event_id로 순서), 우선순위 섞음
        await c.add_event(1, T0 + 10)
        await c.add_event(2, T0 + 10, priority="LOW")
        await c.add_event(3, T0 + 10)
        await c.add_event(4, T0 + 20, priority="LOW")
        await c.add_event(5, T0 + 5)

        desc = [eid(4), eid(3), eid(2), eid(1), eid(5)]
        assert await c.ids() == desc
        assert await c.walk() == desc
        assert await c.walk(sort="asc") == list(reversed(desc))
        # NORMAL 먼저, 같은 우선순위는 시작 최신순(같은 밀리초는 event_id 내림차순)
        prio = [eid(3), eid(1), eid(5), eid(4), eid(2)]
        assert await c.ids(sort="priority") == prio
        assert await c.walk(sort="priority") == prio

    run(fn)


def test_include_total_and_page_size():
    async def fn(c: Ctx):
        for n in range(1, 6):
            await c.add_event(n, T0 + n, priority="LOW" if n % 2 else "NORMAL")
        body = await c.events(size=2, include_total="true")
        assert len(body["items"]) == 2 and body["next_cursor"] and body["total_count"] == 5
        body2 = await c.events(size=2, include_total="true", cursor=body["next_cursor"])
        assert body2["total_count"] == 5  # 같은 필터 기준 전체 개수(커서와 무관)
        assert (await c.events(priority="NORMAL", include_total="true"))["total_count"] == 2
        assert len((await c.events())["items"]) == 5  # 기본 size 20

    run(fn)


def test_cursor_from_other_sort_is_400():
    async def fn(c: Ctx):
        await c.add_event(1, T0 + 1)
        await c.add_event(2, T0 + 2)
        cursor = (await c.events(size=1))["next_cursor"]
        res = await c.get("/api/v1/events", camera_id=c.cam, sort="asc", cursor=cursor)
        assert res.status_code == 400
        assert res.json()["error"]["code"] == "INVALID_PARAMETER"

    run(fn)


def test_updated_since_orders_by_updated_at_and_includes_boundary():
    async def fn(c: Ctx):
        await c.add_event(1, T0 + 1, updated_at=T0 + 300)
        await c.add_event(2, T0 + 2, updated_at=T0 + 100)
        await c.add_event(3, T0 + 3, updated_at=T0 + 100)
        await c.add_event(4, T0 + 4, updated_at=T0 + 50)
        expected = [eid(2), eid(3), eid(1)]  # updated_at, event_id 오름차순, 경계(=) 포함
        assert await c.ids(updated_since=T0 + 100) == expected
        assert await c.ids(updated_since=T0 + 100, sort="desc") == expected  # sort 무시
        assert await c.walk(updated_since=T0 + 100) == expected

    run(fn)


# ---------- C-01 ----------


def _camera(body: dict, cam: str) -> dict:
    (item,) = [i for i in body["items"] if i["camera_id"] == cam]
    return item


def test_camera_roi_config():
    async def fn(c: Ctx):
        path = f"/api/v1/cameras/{c.cam}/rois"
        initial = await c.get(path)
        assert initial.json() == {"camera_id": c.cam, **default_roi_config(), "applied": None}

        saved = {**default_roi_config(), "config_version": 1, "updated_at": T0}
        async with c.engine.begin() as conn:
            await conn.execute(update(Camera).where(Camera.camera_id == c.cam).values(roi_config=saved))
        assert (await c.get(path)).json() == {"camera_id": c.cam, **saved, "applied": None}
        missing = await c.get(f"/api/v1/cameras/{c.cam}-missing/rois")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "CAMERA_NOT_FOUND"

    run(fn)


def test_cameras_before_first_status(monkeypatch):
    monkeypatch.delenv("WEBRTC_BASE_URL", raising=False)

    async def fn(c: Ctx):
        res = await c.get("/api/v1/cameras")
        assert res.status_code == 200
        body = res.json()
        assert body["next_cursor"] is None
        assert _camera(body, c.cam) == {
            "camera_id": c.cam,
            "name": "테스트 카메라",
            "site": "테스트",
            "is_ir": False,
            "webrtc_url": None,
            "status": None,
            "last_frame_ts": None,
        }

    run(fn)


def test_cameras_with_status_and_webrtc_base(monkeypatch):
    monkeypatch.setenv("WEBRTC_BASE_URL", "https://example.test/webrtc/")

    async def fn(c: Ctx):
        item = _camera((await c.get("/api/v1/cameras")).json(), c.cam)
        assert item["webrtc_url"] == f"https://example.test/webrtc/{c.cam}/whep"
        assert (item["status"], item["last_frame_ts"]) == ("online", 1796212800000)

    run(fn, engine_status={"state": "online", "last_frame_ts": 1796212800000, "ts": 1})


# ---------- E-02 이벤트 상세 ----------

DETAIL_FIELDS = set(next(iter(DETAILS.values())))  # W-03 mock _detail()과 같은 키


async def _detail(c: Ctx, event_id: str) -> dict:
    res = await c.get(f"/api/v1/events/{event_id}")
    assert res.status_code == 200, res.text
    return res.json()


def test_detail_intrusion_fields():
    async def fn(c: Ctx):
        event_id = await c.add_event(
            1, T0 + 1, rule={"type": "intrusion", "min_ms": 1000}, quick_status="PERSON",
            quick_result={"summary": "사람 1명 진입", "confidence": 0.9, "is_person": True},
        )  # fmt: skip
        body = await _detail(c, event_id)
        assert set(body) == DETAIL_FIELDS
        assert body["event_id"] == event_id
        assert (body["camera_id"], body["camera_name"], body["is_ir"]) == (c.cam, "테스트 카메라", False)
        assert (body["type"], body["state"], body["track_id"], body["roi_id"]) == ("intrusion", "start", 1, "roi-full")
        assert body["rule"] == {"type": "intrusion", "min_ms": 1000}
        assert (body["entered_at"], body["started_at"], body["updated_at"]) == (T0 + 1, T0 + 1, T0 + 1)
        assert (body["ended_at"], body["end_reason"], body["priority"]) == (None, None, "NORMAL")
        assert body["quick"] == {"status": "PERSON", "summary": "사람 1명 진입", "confidence": 0.9}
        for key in ("appearance", "snapshot", "clip_assessment", "dispatch", "operator_label"):
            assert body[key] is None, key
        # T0은 미래라 녹화를 조회하지 않고 recording이다
        assert body["clip"] == {
            "start_at": T0 + 1 - 10_000, "end_at": T0 + 1 + 10_000,
            "status": "recording", "segments": [], "gaps": [], "url": None,
        }  # fmt: skip
        assert body["suspected_false_positive"] is False
        assert body["review"] == {"status": "WAITING", "reviewed_by": None, "reviewed_at": None}

    run(fn)


def test_detail_snapshot_from_vlm_input():
    async def fn(c: Ctx):
        bbox = [0.4123, 0.3011, 0.4987, 0.882]
        ref = {"ts": T0 + 2, "path": f"{c.cam}/{eid(2)}.jpg"}
        with_snap = await c.add_event(2, T0 + 2, vlm_input={"snapshot": ref, "bbox": bbox, "frame_objects": []})
        no_snap = await c.add_event(3, T0 + 3, vlm_input={"snapshot": None, "bbox": bbox, "frame_objects": []})
        body = await _detail(c, with_snap)
        assert body["snapshot"] == {
            "ts": T0 + 2, "url": f"/api/v1/snapshots/{c.cam}/{eid(2)}.jpg", "track_id": 2, "bbox": bbox,
        }  # fmt: skip
        assert (await _detail(c, no_snap))["snapshot"] is None

    run(fn)


def test_detail_loitering_clip_done():
    async def fn(c: Ctx):
        result = {"attempt": 1, "summary": "배회 아님", "is_false_positive": True, "dispatch_needed": False}
        event_id = await c.add_event(
            1, T0 + 1, type="loitering", quick_status="PERSON", clip_status="DONE", clip_result=result
        )
        body = await _detail(c, event_id)
        assert body["clip_assessment"] == {"status": "DONE", "attempt": 1, "last_success": result}
        assert body["suspected_false_positive"] is True

        pending = await c.add_event(2, T0 + 2, type="fall", quick_status="NOT_PERSON")
        body = await _detail(c, pending)
        assert body["clip_assessment"] == {"status": "PENDING", "attempt": 1, "last_success": None}
        assert body["suspected_false_positive"] is True  # 구간 결과가 없으면 즉시 판정 기준

    run(fn)


def test_detail_quick_not_person_without_clip():
    async def fn(c: Ctx):
        event_id = await c.add_event(1, T0 + 1, quick_status="NOT_PERSON", quick_result={"summary": "그림자"})
        body = await _detail(c, event_id)
        assert body["clip_assessment"] is None
        assert body["quick"] == {"status": "NOT_PERSON", "summary": "그림자", "confidence": None}
        assert body["suspected_false_positive"] is True

    run(fn)


def test_detail_review_rejected_and_dispatch():
    async def fn(c: Ctx):
        rejected = await c.add_event(1, T0 + 1, reviewed_at=T0 + 50)
        assert (await _detail(c, rejected))["review"] == {
            "status": "REJECTED", "reviewed_by": None, "reviewed_at": T0 + 50,
        }  # fmt: skip

        d = await c.add_dispatch("SENT")
        a = await c.add_event(2, T0 + 2, dispatch_id=d, reviewed_at=T0, reviewed_by=c.user)
        b = await c.add_event(3, T0 + 3, dispatch_id=d, reviewed_at=T0, reviewed_by=c.user)
        body = await _detail(c, b)
        assert body["review"] == {"status": "DISPATCHED", "reviewed_by": c.user, "reviewed_at": T0}
        assert body["dispatch"] == {
            "dispatch_id": d, "status": "SENT", "event_ids": [a, b], "assignee": None,
            "assigned_at": None, "sent_at": None, "completed_at": None, "appearance_status": None,
        }  # fmt: skip

    run(fn)


@pytest.mark.parametrize("recordings,status,segments,gaps", [
    pytest.param([(0, 60_000)], "ready", [(0, 60_000)], [], id="full"),
    pytest.param([(0, 20_000), (20_000, 60_000)], "ready", [(0, 20_000), (20_000, 60_000)], [], id="split-no-gap"),
    pytest.param([(0, 20_000), (25_000, 60_000)], "ready", [(0, 20_000), (25_000, 60_000)], [(20_000, 25_000)],
                 id="middle-gap"),
    pytest.param([], "unavailable", [], [], id="no-recording"),
])  # fmt: skip
def test_detail_clip(recordings, status, segments, gaps):
    """진입 30초 뒤 발생한 배회. 재생 범위는 진입 10초 전부터 종료 10초 후까지 60초다."""
    playback = FakePlayback(recordings)
    entered = now_ms() - 3_600_000
    start = entered - 10_000

    async def fn(c: Ctx):
        event_id = await c.add_event(
            1, entered + 30_000, type="loitering", entered_at=entered, ended_at=entered + 40_000, state="end"
        )
        body = await _detail(c, event_id)
        assert set(body) == DETAIL_FIELDS  # stream_path 등 내부 값이 없다
        assert body["clip"] == {
            "start_at": start, "end_at": start + 60_000, "status": status, "url": None,
            "segments": [{"start_at": start + a, "end_at": start + b} for a, b in segments],
            "gaps": [{"start_at": start + a, "end_at": start + b} for a, b in gaps],
        }  # fmt: skip
        assert body["clip_assessment"]["status"] == "PENDING"  # 구간 판정 상태와 영상 상태는 별개
        assert playback.calls == [(c.cam, "site/entrance", Span(start, start + 60_000))]
        await c.events()  # 목록은 녹화를 조회하지 않는다
        assert len(playback.calls) == 1

    run(fn, playback=playback, stream_path="site/entrance")


def test_detail_clip_expired():
    async def fn(c: Ctx):
        event_id = await c.add_event(1, now_ms() - RETENTION_MS - 60_000)
        assert (await _detail(c, event_id))["clip"]["status"] == "expired"

    run(fn, playback=FakePlayback([]))


def test_detail_playback_failure():
    """영상 서버가 꺼져 있어도 이벤트 정보는 그대로 나오고 clip만 조회 실패를 알린다."""
    started = now_ms() - 3_600_000

    async def fn(c: Ctx):
        event_id = await c.add_event(1, started, quick_status="PERSON", quick_result={"summary": "사람 1명 진입"})
        body = await _detail(c, event_id)
        assert set(body) == DETAIL_FIELDS
        assert body["clip"] == {
            "start_at": started - 10_000, "end_at": started + 10_000,
            "status": "error", "segments": [], "gaps": [], "url": None,
        }  # fmt: skip
        assert (body["event_id"], body["quick"]["summary"]) == (event_id, "사람 1명 진입")
        assert body["review"]["status"] == "WAITING"

    run(fn, playback=FakePlayback(PlaybackError("Playback 연결 실패: ConnectError")))


def test_detail_not_found_and_invalid_id():
    async def fn(c: Ctx):
        res = await c.get(f"/api/v1/events/{uuid.uuid4()}")
        assert res.status_code == 404
        assert res.json() == {"error": {"code": "EVENT_NOT_FOUND", "message": "해당 이벤트가 없습니다."}}

        res = await c.get("/api/v1/events/not-a-uuid")
        assert res.status_code == 400
        assert res.json()["error"]["code"] == "INVALID_PARAMETER"

        # 목록 경로는 상세 라우트에 가려지지 않는다
        assert (await c.events())["items"] == []

    run(fn)
