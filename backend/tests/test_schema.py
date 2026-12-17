"""스키마 스모크 테스트 (WBS 3.9).

마이그레이션을 적용한 빈 DB가 필요하다. DATABASE_URL이 없으면 건너뛴다.
    cd backend && alembic upgrade head && pytest -q
각 테스트는 트랜잭션 안에서 실행하고 롤백하므로 DB에 데이터가 남지 않는다.
"""

import asyncio
import json
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.db.models import Camera, DetectionFrame, Event, Operator

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples"

pytestmark = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL"), reason="DATABASE_URL 없음"
)


def run_in_rollback(fn):
    """fn(session)을 트랜잭션 안에서 실행하고 항상 롤백한다."""

    async def main():
        engine = create_async_engine(os.environ["DATABASE_URL"])
        try:
            async with engine.connect() as conn:
                trans = await conn.begin()
                try:
                    async with AsyncSession(bind=conn, join_transaction_mode="create_savepoint") as session:
                        await fn(session)
                finally:
                    await trans.rollback()
        finally:
            await engine.dispose()

    asyncio.run(main())


def load(name: str) -> dict:
    return json.loads((SAMPLES / name).read_text(encoding="utf-8"))


def camera(camera_id: str = "cam1") -> Camera:
    return Camera(
        camera_id=camera_id, name="테스트", site="테스트", is_ir=False, stream_path=camera_id
    )


def event_from_sample(msg: dict, **overrides) -> Event:
    """MQTT events 메시지 → events 행 (3.14 저장 로직의 최소 형태)."""
    values = dict(
        event_id=uuid.UUID(msg["event_id"]),
        camera_id=msg["camera_id"],
        track_id=msg["track_id"],
        roi_id=msg["roi_id"],
        type=msg["type"],
        state=msg["state"],
        last_seq=msg["seq"],
        entered_at=msg["entered_at"],
        started_at=msg["started_at"],
        last_event_ts=msg["ts"],
        ended_at=msg["ended_at"],
        end_reason=msg["end_reason"],
        rule=msg["rule"],
        quick_status="PENDING" if msg.get("snapshot") else "SKIPPED",
        updated_at=msg["ts"],
    )
    values.update(overrides)
    return Event(**values)


def test_sample_detection_and_event_are_stored():
    async def fn(s: AsyncSession):
        det = load("detections.json")
        ev = load("event_start.json")
        s.add(camera(det["camera_id"]))
        await s.flush()
        s.add(
            DetectionFrame(
                camera_id=det["camera_id"],
                engine_run_id=uuid.UUID(det["engine_run_id"]),
                frame_seq=det["frame_seq"],
                ts=det["ts"],
                recv_ts=det["recv_ts"],
                ts_source=det["ts_source"],
                width=det["width"],
                height=det["height"],
                objects=det["objects"],
            )
        )
        s.add(event_from_sample(ev))
        await s.flush()
        saved = await s.get(Event, uuid.UUID(ev["event_id"]))
        assert saved.priority == "NORMAL"  # server_default
        assert saved.rule == ev["rule"]  # JSON 통째 저장
        assert saved.started_at > 2**31  # BIGINT

    run_in_rollback(fn)


def test_enum_values_are_not_checked_in_db():
    """열거값 목록은 Pydantic에서 검증하고 DB에는 CHECK가 없다(설계서 1장).
    MQTT에서 오는 모르는 값(type·state·end_reason)도 저장된다(MQTT 규격서 1.4)."""

    async def fn(s: AsyncSession):
        ev = load("event_start.json")
        s.add(camera(ev["camera_id"]))
        s.add(Operator(user_id=str(uuid.uuid4()), login_id="u1", name="x", role="NEW_ROLE"))
        await s.flush()
        s.add(
            event_from_sample(
                ev,
                type="new_type",
                state="new_state",
                end_reason="new_reason",
                quick_status="NEW",
                priority="NEW",
            )
        )
        await s.flush()

    run_in_rollback(fn)


@pytest.mark.parametrize(
    "overrides",
    [
        {"false_positive_type": "mannequin"},  # 라벨 없이 오탐 종류만
        {"operator_label": "PERSON", "false_positive_type": "mannequin"},
        {"operator_label": "FALSE_POSITIVE"},  # FALSE_POSITIVE인데 오탐 종류 없음
    ],
)
def test_false_positive_type_check_rejects(overrides):
    async def fn(s: AsyncSession):
        ev = load("event_start.json")
        s.add(camera(ev["camera_id"]))
        await s.flush()
        s.add(event_from_sample(ev, **overrides))
        with pytest.raises(IntegrityError):
            await s.flush()

    run_in_rollback(fn)


@pytest.mark.parametrize(
    "overrides",
    [
        {},  # 라벨 미입력
        {"operator_label": "PERSON"},
        {"operator_label": "FALSE_POSITIVE", "false_positive_type": "mannequin"},
    ],
)
def test_false_positive_type_check_accepts(overrides):
    async def fn(s: AsyncSession):
        ev = load("event_start.json")
        s.add(camera(ev["camera_id"]))
        await s.flush()
        s.add(event_from_sample(ev, **overrides))
        await s.flush()

    run_in_rollback(fn)


def test_event_for_unregistered_camera_is_rejected():
    async def fn(s: AsyncSession):
        s.add(event_from_sample(load("event_start.json"), camera_id="cam-unknown"))
        with pytest.raises(IntegrityError):
            await s.flush()

    run_in_rollback(fn)


@pytest.mark.parametrize("camera_id", ["Cam1", "cam_1", "cam 1", ""])
def test_camera_id_format_is_checked(camera_id):
    async def fn(s: AsyncSession):
        s.add(camera(camera_id))
        with pytest.raises(IntegrityError):
            await s.flush()

    run_in_rollback(fn)


def test_seed_cameras_is_idempotent():
    """시드는 두 번 돌려도 cam1~cam4 네 행이고, 기존 설정을 덮어쓰지 않는다."""
    from sqlalchemy import select, update

    from app.db.seed import seed_cameras

    async def fn(s: AsyncSession):
        conn = await s.connection()
        assert sorted(await seed_cameras(conn)) == ["cam1", "cam2", "cam3", "cam4"]
        await conn.execute(
            update(Camera).where(Camera.camera_id == "cam1").values(name="바뀐 이름")
        )
        assert await seed_cameras(conn) == []
        rows = {c.camera_id: c for c in (await s.scalars(select(Camera))).all()}
        assert set(rows) == {"cam1", "cam2", "cam3", "cam4"}
        assert rows["cam1"].name == "바뀐 이름"
        assert rows["cam1"].site == "본관 앞 광장"
        assert rows["cam2"].stream_path == "cam2"
        cfg = rows["cam2"].roi_config
        assert cfg["config_version"] is None and cfg["updated_at"] is None
        assert cfg["common"] is None
        assert [r["roi_id"] for r in cfg["rois"]] == ["roi-full"]
        assert cfg["rois"][0]["rules"] == [
            {"type": "fall", "aspect_ratio_min": 1.2, "hold_ms": 2000, "clear_ms": 3000, "schedule": None}
        ]

    run_in_rollback(fn)
