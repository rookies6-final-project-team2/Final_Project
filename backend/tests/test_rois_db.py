"""R-01·R-02 통합 테스트. 마이그레이션된 PostgreSQL에서 임시 카메라만 사용한다."""

import asyncio
import os
from contextlib import asynccontextmanager
from copy import deepcopy
from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import delete, insert, null, select
from sqlalchemy.ext.asyncio import create_async_engine

from app.api import cameras
from app.db.models import Camera
from app.main import app
from app.mqtt.publisher import RoiPublisher
from app.roi_defaults import default_roi_config

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL 없음")

STATUS = {"state": "online", "last_frame_ts": 123456789}


@asynccontextmanager
async def temporary_cameras(monkeypatch, *configs, engine_status=STATUS):
    engine = create_async_engine(os.environ["DATABASE_URL"])
    ids = [f"t-{uuid4().hex[:12]}" for _ in configs]
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "roi_publisher", MagicMock(spec=RoiPublisher), raising=False)
    try:
        async with engine.begin() as conn:
            for camera_id, config in zip(ids, configs):
                await conn.execute(insert(Camera).values(
                    camera_id=camera_id, name=camera_id, site="test", is_ir=False,
                    stream_path=camera_id, roi_config=config, engine_status=engine_status,
                ))
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
                yield client, engine, ids
        finally:
            async with engine.begin() as conn:
                await conn.execute(delete(Camera).where(Camera.camera_id.in_(ids)))
    finally:
        await engine.dispose()


def url(camera_id):
    return f"/api/v1/cameras/{camera_id}/rois"


def payload(version, cooldown=10000):
    return {
        "config_version": version,
        "common": {"track_lost_ms": 1500, "cooldown_ms": cooldown},
        "rois": default_roi_config()["rois"],
    }


async def check_saved(client, engine, camera_id, body, response):
    assert response.status_code == 200
    saved = response.json()
    assert saved["updated_at"] > 0
    config = {
        **body,
        "config_version": (body["config_version"] or 0) + 1,
        "updated_at": saved["updated_at"],
    }
    assert saved == {"camera_id": camera_id, **config, "applied": None}
    assert (await client.get(url(camera_id))).json() == saved
    async with engine.connect() as conn:
        stmt = select(Camera.roi_config, Camera.engine_status).where(Camera.camera_id == camera_id)
        row = (await conn.execute(stmt)).one()
        assert row.roi_config == config
        assert row.engine_status == STATUS


@pytest.mark.parametrize("initial", [null(), {}, default_roi_config()], ids=["sql-null", "empty", "seed"])
def test_replace_rois(monkeypatch, initial):
    async def run():
        async with temporary_cameras(monkeypatch, initial, {}) as (client, engine, ids):
            camera, other = ids
            original = (await client.get(url(other))).json()
            body = payload(None)
            body["rois"].append({
                "roi_id": "roi-door", "name": "출입구", "enabled": True,
                "polygon": [[0, 0], [1, 0], [0, 1]],
                "rules": [{
                    "type": "loitering", "dwell_ms": 10000, "clear_ms": 3000,
                    "options": {"labels": ["door"], "threshold": None},
                }],
            })
            for version in (None, 1, 2):
                body["config_version"] = version
                if version == 1:
                    body["rois"][1]["rules"][0]["dwell_ms"] = 600000
                    body["common"]["cooldown_ms"] = 5000
                elif version == 2:
                    body["rois"].pop()
                response = await client.put(url(camera), json=body)
                await check_saved(client, engine, camera, body, response)
                app.state.roi_publisher.notify.assert_called_once_with(camera)
                app.state.roi_publisher.notify.reset_mock()
            assert (await client.get(url(other))).json() == original

    asyncio.run(run())


def test_invalid_edit_keeps_saved_config(monkeypatch):
    async def run():
        async with temporary_cameras(monkeypatch, {}) as (client, engine, ids):
            camera = ids[0]
            original = payload(None)
            original["rois"][0]["rules"][0]["schedule"] = {
                "tz": "Asia/Seoul",
                "windows": [{"days": [1], "start": "22:00", "end": "07:00", "label": "night"}],
                "extra": {"enabled": True},
            }
            first = await client.put(url(camera), json=original)
            assert first.status_code == 200
            line = payload(1)
            line["rois"][0]["polygon"] = [[0, 0], [0.5, 0.5], [1, 1]]
            bad_schedule = payload(1)
            bad_schedule["rois"][0]["rules"][0]["schedule"] = {}
            unknown_rule = payload(1, 5000)
            unknown_rule["rois"][0]["rules"].append({"type": "future"})
            for body in (line, bad_schedule, unknown_rule):
                response = await client.put(url(camera), json=body)
                assert response.status_code == 400
                assert response.json()["error"]["code"] == "INVALID_PARAMETER"
                await check_saved(client, engine, camera, original, first)

    asyncio.run(run())


def test_invalid_rule_edit_keeps_saved_config(monkeypatch):
    async def run():
        async with temporary_cameras(monkeypatch, {}) as (client, engine, ids):
            camera = ids[0]
            original = payload(None)
            original["rois"].append({
                "roi_id": "roi-door", "name": "출입구", "enabled": True,
                "polygon": [[0, 0], [1, 0], [0, 1]],
                "rules": [{"type": "intrusion", "min_ms": 500, "clear_ms": 2000}],
            })
            first = await client.put(url(camera), json=original)
            assert first.status_code == 200
            # 두 구역에 각각 fall과 intrusion을 추가해 중복 및 허용 범위 위반을 확인한다.
            for target, source in ((0, 0), (0, 1), (1, 0), (1, 1)):
                edit = deepcopy(original)
                edit["config_version"] = 1
                edit["common"]["cooldown_ms"] = 5000
                edit["rois"][target]["rules"].append(original["rois"][source]["rules"][0])
                response = await client.put(url(camera), json=edit)
                assert response.status_code == 400
                assert response.json()["error"]["code"] == "INVALID_PARAMETER"
                await check_saved(client, engine, camera, original, first)

    asyncio.run(run())


@pytest.mark.parametrize("version", [None, 1])
def test_concurrent_saves(monkeypatch, version):
    async def run():
        async with temporary_cameras(monkeypatch, default_roi_config()) as (client, engine, ids):
            camera = ids[0]
            if version is not None:
                assert (await client.put(url(camera), json=payload(None))).status_code == 200
                app.state.roi_publisher.notify.reset_mock()

            # 두 요청 모두 트랜잭션과 연결을 확보한 뒤 실제 저장 쿼리를 시작한다.
            ready = asyncio.Barrier(2)
            save = cameras.save_roi_config

            async def simultaneous_save(conn, camera_id, **kwargs):
                await asyncio.wait_for(ready.wait(), timeout=5)
                return await save(conn, camera_id, **kwargs)

            monkeypatch.setattr(cameras, "save_roi_config", simultaneous_save)
            bodies = [payload(version, 5000), payload(version, 7000)]
            responses = await asyncio.gather(*(client.put(url(camera), json=b) for b in bodies))
            codes = [r.status_code for r in responses]
            assert sorted(codes) == [200, 409]
            app.state.roi_publisher.notify.assert_called_once_with(camera)
            assert responses[codes.index(409)].json()["error"]["code"] == "CONFIG_CONFLICT"
            winner = codes.index(200)
            await check_saved(client, engine, camera, bodies[winner], responses[winner])

    asyncio.run(run())


def test_rollback_after_update(monkeypatch):
    save = cameras.save_roi_config

    async def fail_after_save(conn, camera_id, **kwargs):
        saved = await save(conn, camera_id, **kwargs)
        assert saved["config_version"] == 2
        raise RuntimeError("failure after update")

    async def run():
        async with temporary_cameras(monkeypatch, {}) as (client, engine, ids):
            camera = ids[0]
            first = await client.put(url(camera), json=payload(None))
            app.state.roi_publisher.notify.reset_mock()
            monkeypatch.setattr(cameras, "save_roi_config", fail_after_save)
            with pytest.raises(RuntimeError, match="failure after update"):
                await client.put(url(camera), json=payload(1, 5000))
            app.state.roi_publisher.notify.assert_not_called()
            await check_saved(client, engine, camera, payload(None), first)

    asyncio.run(run())
