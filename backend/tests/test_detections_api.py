"""E-03 GET /api/v1/events/{event_id}/detections 테스트 (API 설계서 7.3).

마이그레이션을 적용한 DB가 필요하다. DATABASE_URL이 없으면 건너뛴다.
테스트마다 임시 카메라 두 대와 그 카메라의 이벤트·검출 프레임만 만들고 끝나면 지운다.
"""

import os
import uuid

import pytest
from sqlalchemy import delete

from app.db.models import Camera, DetectionFrame
from tests.test_events_api import T0, Ctx, run

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL 없음")

ENTER = T0 + 20_000  # 재생 범위 T0+10000 ~ STARTED+10000
STARTED = T0 + 21_000
ENDED = T0 + 25_000
RUN1 = uuid.UUID("11111111-1111-4111-8111-111111111111")
RUN2 = uuid.UUID("22222222-2222-4222-8222-222222222222")
BOX7 = [0.1, 0.2, 0.3, 0.4]
BOX8 = [0.5, 0.5, 0.6, 0.9]


def obj(track_id, bbox, conf=0.9):
    return {"track_id": track_id, "class": "person", "conf": conf, "bbox": bbox, "roi_ids": []}


class Frames:
    def __init__(self, c: Ctx) -> None:
        self.c = c
        self.other_cam = f"{c.cam}-b"
        self.rows: list[dict] = []

    def add(self, seq, ts, objects, run=RUN1, cam=None):
        self.rows.append(dict(
            camera_id=cam or self.c.cam, engine_run_id=run, frame_seq=seq, ts=ts, recv_ts=ts + 8,
            ts_source="ntp", width=1280, height=720, objects=objects,
        ))  # fmt: skip

    async def save(self):
        async with self.c.engine.begin() as conn:
            await conn.execute(
                Camera.__table__.insert().values(
                    camera_id=self.other_cam, name="다른 카메라", site="테스트", is_ir=False, stream_path=self.other_cam
                )
            )
            if self.rows:
                await conn.execute(DetectionFrame.__table__.insert(), self.rows)


def run_det(fn):
    async def wrapped(c: Ctx):
        f = Frames(c)
        try:
            await fn(c, f)
        finally:
            async with c.engine.begin() as conn:
                await conn.execute(delete(DetectionFrame).where(DetectionFrame.camera_id.in_([c.cam, f.other_cam])))
                await conn.execute(delete(Camera).where(Camera.camera_id == f.other_cam))

    run(wrapped)


async def det(c: Ctx, event_id: str, **params):
    res = await c.client.get(f"/api/v1/events/{event_id}/detections", params=params)
    assert res.status_code == 200, res.text
    return res.json()


async def add_event(c: Ctx, track_id=7, ended_at=ENDED):
    return await c.add_event(
        1, STARTED, track_id=track_id, entered_at=ENTER, ended_at=ended_at, state="end" if ended_at else "start"
    )


def test_only_target_of_same_run_and_camera():
    async def fn(c: Ctx, f: Frames):
        e = await add_event(c)
        # 범위 T0+10000 ~ T0+35000. 500ms 간격
        seq = 0
        for ts in range(T0 + 10_000, T0 + 30_000, 500):
            f.add(seq, ts, [obj(8, BOX8), obj(7, BOX7)] if ts < T0 + 27_000 else [obj(8, BOX8)])
            seq += 1
        # 같은 시각 다른 카메라의 track 7 (다른 사람)
        f.add(0, STARTED, [obj(7, [0.9, 0.9, 1.0, 1.0])], cam=f.other_cam)
        # 엔진 재시작 뒤 같은 번호 7 을 받은 다른 사람
        f.add(0, T0 + 31_000, [obj(7, [0.7, 0.7, 0.8, 0.8])], run=RUN2)
        f.add(1, T0 + 31_500, [obj(7, [0.7, 0.7, 0.8, 0.8])], run=RUN2)
        await f.save()

        body = await det(c, e)
        assert (body["event_id"], body["width"], body["height"]) == (e, 1280, 720)
        frames = body["frames"]
        assert frames[0]["ts"] == T0 + 10_000 and frames[-1]["ts"] == T0 + 29_500
        assert all(fr["ts"] < T0 + 31_000 for fr in frames)  # RUN2 제외
        seen = {tuple(fr["bbox"]) for fr in frames if fr["bbox"] is not None}
        assert seen == {tuple(BOX7)}  # 다른 사람 · 다른 카메라 박스 없음
        hidden = [fr for fr in frames if fr["bbox"] is None]
        assert hidden[0]["ts"] == T0 + 27_000 and all(fr["conf"] is None for fr in hidden)
        assert frames[0]["conf"] == 0.9
        # 마지막 프레임 뒤 ~ 범위 끝은 공백 (RUN2 구간 포함)
        assert body["gaps"] == [{"start_ts": T0 + 29_501, "end_ts": T0 + 35_000}]

    run_det(fn)


def test_gaps_reorder_and_step():
    async def fn(c: Ctx, f: Frames):
        e = await add_event(c)
        rows = [
            (0, T0 + 10_000, True), (1, T0 + 10_500, True), (2, T0 + 11_000, True),
            (3, T0 + 14_000, True),          # ts 3초 건너뜀 → 공백
            (4, T0 + 14_500, True),
            (6, T0 + 15_000, True),          # frame_seq 건너뜀 → 공백
            (7, T0 + 15_000, True),          # 중복 시각 → 버림
            (8, T0 + 14_900, True),          # 역순 시각 → 버림
            (9, T0 + 15_500, False), (10, T0 + 16_000, False), (11, T0 + 16_500, False),
            (12, T0 + 17_000, True), (13, T0 + 17_500, True), (14, T0 + 18_000, True),
            (15, T0 + 18_500, True), (16, T0 + 19_000, True), (17, T0 + 19_500, True),
            (18, T0 + 20_000, True), (19, T0 + 20_500, True), (20, T0 + 21_000, True),
        ]  # fmt: skip
        for seq, ts, visible in rows:
            f.add(seq, ts, [obj(7, BOX7)] if visible else [])
        await f.save()

        body = await det(c, e)
        ts = [fr["ts"] for fr in body["frames"]]
        assert T0 + 14_900 not in ts and ts.count(T0 + 15_000) == 1 and ts == sorted(ts)
        assert body["gaps"] == [
            {"start_ts": T0 + 11_001, "end_ts": T0 + 14_000},
            {"start_ts": T0 + 14_501, "end_ts": T0 + 15_000},
            {"start_ts": T0 + 21_001, "end_ts": T0 + 35_000},
        ]

        stepped = await det(c, e, step=5)
        assert stepped["gaps"] == body["gaps"]  # step 과 상관없이 공백 유지
        st = [fr["ts"] for fr in stepped["frames"]]
        assert len(st) < len(ts)
        # 공백 앞뒤 · 보임 전환 프레임은 남는다
        for must in (T0 + 11_000, T0 + 14_000, T0 + 14_500, T0 + 15_000, T0 + 15_500, T0 + 17_000, T0 + 21_000):
            assert must in st, must

    run_det(fn)


def test_run_found_without_exact_start_frame():
    async def fn(c: Ctx, f: Frames):
        e = await add_event(c)
        # started_at 프레임이 저장되지 않았고, 진입~발생 사이에만 대상 프레임이 있음
        f.add(0, ENTER + 200, [obj(7, BOX7)])
        f.add(1, ENTER + 700, [obj(7, BOX7)])
        f.add(0, ENTER + 300, [obj(7, BOX8)], run=RUN2)  # 발생 시각에서 더 먼 다른 실행
        await f.save()
        body = await det(c, e)
        assert [fr["ts"] for fr in body["frames"]] == [ENTER + 200, ENTER + 700]

    run_det(fn)


def test_no_detections_is_empty_not_404():
    async def fn(c: Ctx, f: Frames):
        e = await add_event(c, ended_at=None)
        f.add(0, STARTED, [obj(9, BOX8)])  # 다른 사람만 있음 → 대상 실행 확정 불가
        await f.save()
        body = await det(c, e)
        assert body == {
            "event_id": e, "width": None, "height": None, "frames": [],
            "gaps": [{"start_ts": T0 + 10_000, "end_ts": STARTED + 10_000}],
        }  # fmt: skip

    run_det(fn)


def test_validation():
    async def fn(c: Ctx, f: Frames):
        e = await add_event(c)
        await f.save()
        for bad in ("0", "-1", "1.5", "a"):
            res = await c.client.get(f"/api/v1/events/{e}/detections", params={"step": bad})
            assert (res.status_code, res.json()["error"]["code"]) == (400, "INVALID_PARAMETER"), bad
        res = await c.client.get("/api/v1/events/not-uuid/detections")
        assert (res.status_code, res.json()["error"]["code"]) == (400, "INVALID_PARAMETER")
        res = await c.client.get(f"/api/v1/events/{uuid.uuid4()}/detections")
        assert (res.status_code, res.json()["error"]["code"]) == (404, "EVENT_NOT_FOUND")

    run_det(fn)
