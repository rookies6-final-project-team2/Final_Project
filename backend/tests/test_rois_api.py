"""R-01 실제 라우터와 조회 쿼리를 검증한다. DB 연결만 대체한다."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from app.main import app
from app.roi_defaults import default_roi_config


def test_default_roi_is_independent_per_camera():
    first = default_roi_config()["rois"][0]
    second = default_roi_config()["rois"][0]
    first["enabled"] = False
    first["polygon"][0][0] = 0.25
    first["rules"][0]["hold_ms"] = 5000

    assert second["enabled"] is True
    assert second["polygon"][0] == [0, 0]
    assert second["rules"][0]["hold_ms"] == 2000
    assert default_roi_config()["rois"][0] == second


@pytest.fixture
def query(monkeypatch):
    engine = MagicMock()
    conn = AsyncMock(spec=AsyncConnection)
    engine.connect.return_value.__aenter__.return_value = conn
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    conn.execute.return_value = MagicMock()
    return conn.execute


def get(camera_id):
    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(f"/api/v1/cameras/{camera_id}/rois")

    return asyncio.run(run())


@pytest.mark.parametrize("config", [None, {}, default_roi_config()])
def test_initial_roi(query, config):
    query.return_value.one_or_none.return_value = SimpleNamespace(roi_config=config)
    response = get("cam1")
    assert response.status_code == 200
    body = response.json()
    assert body == {"camera_id": "cam1", **default_roi_config(), "applied": None}
    assert body["rois"][0]["roi_id"] == "roi-full"
    assert body["rois"][0]["rules"][0]["type"] == "fall"


def test_saved_roi(query):
    common = {"track_lost_ms": 1500, "cooldown_ms": 10000}
    config = {
        "config_version": 3,
        "updated_at": 1795440000000,
        "common": {**common, "min_conf": 0.1},
        "rois": [{
            "roi_id": "roi-door",
            "name": "출입구",
            "enabled": True,
            "polygon": [[0, 0], [0.8, 0], [0, 1]],
            "rules": [{"type": "loitering", "dwell_ms": 30000, "schedule": None}],
        }],
    }
    query.return_value.one_or_none.return_value = SimpleNamespace(roi_config=config)
    response = get("cam-2")
    assert response.status_code == 200
    assert response.json() == {"camera_id": "cam-2", **config, "common": common, "applied": None}
    stmt = query.await_args.args[0]
    assert "cam-2" in stmt.compile().params.values()


def test_missing_metadata_and_rule_min_conf(query):
    rule = {"type": "loitering", "dwell_ms": 30000, "schedule": None}
    roi = {
        **default_roi_config()["rois"][0],
        "roi_id": "roi-door",
        "rules": [{**rule, "min_conf": 0.1}, {"type": "intrusion", "min_conf": 0.2}],
    }
    query.return_value.one_or_none.return_value = SimpleNamespace(roi_config={"rois": [roi]})
    response = get("cam1")
    assert response.status_code == 200
    body = response.json()
    assert body["config_version"] is body["updated_at"] is body["common"] is None
    assert body["rois"][0]["rules"] == [rule, {"type": "intrusion"}]
    assert "min_conf" in roi["rules"][0]


def test_missing_saved_rois_preserves_version_and_warns(query, caplog):
    query.return_value.one_or_none.return_value = SimpleNamespace(roi_config={"config_version": 3})
    response = get("cam1")
    assert response.status_code == 200
    assert response.json()["config_version"] == 3
    assert response.json()["rois"] == []
    assert "cam1" in caplog.text


def test_explicit_empty_rois_are_not_replaced(query):
    query.return_value.one_or_none.return_value = SimpleNamespace(roi_config={"rois": []})
    assert get("cam1").json()["rois"] == []


def test_unregistered_camera(query):
    query.return_value.one_or_none.return_value = None
    response = get("cam99")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "CAMERA_NOT_FOUND"


def test_invalid_camera_id(query):
    response = get("Bad_Id")
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"
    query.assert_not_awaited()
