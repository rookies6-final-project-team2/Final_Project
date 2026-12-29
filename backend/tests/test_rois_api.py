"""R-01·R-02 실제 라우터와 쿼리를 검증한다. DB 연결과 발행기는 대체한다."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import aiomqtt
import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from app.config import MqttSettings, RoiSettings
from app.main import app
from app.mqtt import subscriber
from app.mqtt.publisher import RoiPublisher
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
    engine.begin.return_value.__aenter__.return_value = conn
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "roi_publisher", MagicMock(spec=RoiPublisher), raising=False)
    conn.execute.return_value = MagicMock()
    return conn.execute


def request_rois(method, camera_id, **kwargs):
    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, f"/api/v1/cameras/{camera_id}/rois", **kwargs)

    return asyncio.run(run())


def get(camera_id):
    return request_rois("GET", camera_id)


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


@pytest.fixture
def payload():
    rois = default_roi_config()["rois"]
    rois.append({
        "roi_id": "roi-door", "name": "출입구", "enabled": True,
        "polygon": [[0, 0], [1, 0], [0, 1]],
        "rules": [{"type": "intrusion", "min_ms": 500, "clear_ms": 2000}],
    })
    return {
        "config_version": None,
        "common": {"track_lost_ms": 1500, "cooldown_ms": 10000},
        "rois": rois,
    }


@pytest.mark.parametrize(("status", "expected"), [
    (None, None),
    ({"state": "online"}, None),
    ({"state": "offline", "config_source": None, "config_version": None}, None),
    ({"state": "offline", "config_source": "mqtt", "config_version": 1}, None),
    ({"state": "online", "config_source": "unknown", "config_version": 1}, None),
    ({"state": "online", "config_source": "none", "config_version": None},
     {"config_source": "none", "config_version": None}),
    ({"state": "online", "config_source": "file", "config_version": 1},
     {"config_source": "file", "config_version": 1}),
    ({"state": "reconnecting", "config_source": "mqtt", "config_version": 1},
     {"config_source": "mqtt", "config_version": 1}),
    ({"state": "online", "config_source": "mqtt", "config_version": 1, "last_error": "roi config invalid"},
     {"config_source": "mqtt", "config_version": 1}),
])
def test_applied_uses_engine_status_on_read_and_save(query, payload, status, expected):
    """저장 버전이 바뀌어도 엔진이 보고한 출처·버전만 applied로 반환한다."""
    payload["config_version"] = 1
    query.return_value.one_or_none.return_value = SimpleNamespace(roi_config=payload, engine_status=status)
    current = get("cam1")
    assert current.status_code == 200
    assert current.json()["config_version"] == 1
    assert current.json()["applied"] == expected

    saved = request_rois("PUT", "cam1", json=payload)
    assert saved.status_code == 200
    assert saved.json()["config_version"] == 2
    assert saved.json()["applied"] == expected
    update_params = query.await_args.args[0].compile().params
    assert "engine_status" not in update_params
    assert "applied" not in update_params["roi_config"]


@pytest.mark.parametrize("version", [None, 3])
def test_save_rois(query, payload, version, monkeypatch):
    """정상 커밋을 마친 뒤에만 발행기에 카메라 ID를 한 번 넘긴다."""
    notify = app.state.roi_publisher.notify
    transaction = app.state.engine.begin.return_value
    notify.side_effect = lambda camera_id: transaction.__aexit__.assert_awaited_once_with(None, None, None)
    monkeypatch.setattr("app.query.cameras.now_ms", lambda: 1798000000000)
    query.return_value.one_or_none.return_value = SimpleNamespace(roi_config={"config_version": version})
    payload["config_version"] = version
    payload["rois"][1]["rules"][0]["options"] = {"threshold": 0.7}
    response = request_rois("PUT", "cam-2", json=payload)
    assert response.status_code == 200
    saved = {**payload, "config_version": (version or 0) + 1, "updated_at": 1798000000000}
    assert response.json() == {"camera_id": "cam-2", **saved, "applied": None}
    select_call, update_call = query.await_args_list
    assert "cam-2" in select_call.args[0].compile().params.values()
    update_params = update_call.args[0].compile().params
    assert "cam-2" in update_params.values()
    assert update_params["roi_config"] == saved
    notify.assert_called_once_with("cam-2")


def test_failed_commit_does_not_notify(query, payload):
    """UPDATE가 끝나도 커밋이 실패하면 발행하지 않는다."""
    query.return_value.one_or_none.return_value = SimpleNamespace(roi_config={})
    app.state.engine.begin.return_value.__aexit__.side_effect = RuntimeError("commit failed")
    with pytest.raises(RuntimeError, match="commit failed"):
        request_rois("PUT", "cam1", json=payload)
    app.state.roi_publisher.notify.assert_not_called()


def test_save_while_broker_unavailable(query, payload, monkeypatch):
    """브로커 접속 실패로 재접속을 기다리는 동안에도 저장은 200으로 끝난다."""
    query.return_value.one_or_none.return_value = SimpleNamespace(roi_config={})
    service = RoiPublisher(app.state.engine, RoiSettings(0.10, {}))
    monkeypatch.setattr(app.state, "roi_publisher", service)
    settings = MqttSettings("broker", 1883, "test", None, None, None)

    async def run():
        offline = asyncio.Event()

        async def unavailable():
            offline.set()
            raise aiomqtt.MqttError("broker offline")

        client = MagicMock()
        client.__aenter__.side_effect = unavailable
        monkeypatch.setattr(subscriber, "make_client", lambda settings: client)
        task = asyncio.create_task(subscriber.run_subscriber(settings, AsyncMock(), publisher=service))
        try:
            await asyncio.wait_for(offline.wait(), 1)
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
                response = await asyncio.wait_for(api.put("/api/v1/cameras/cam1/rois", json=payload), 1)
            assert response.status_code == 200
            assert response.json()["config_version"] == 1
            assert response.json()["applied"] is None
            assert service._pending == {"cam1"}
        finally:
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

    asyncio.run(run())


@pytest.mark.parametrize("camera_id,ms", [
    ("Bad_Id", 10000), ("cam1", 9999), ("cam1", 600001),
])
def test_invalid_save_skips_db(query, payload, camera_id, ms):
    payload["rois"][1]["rules"].append({"type": "loitering", "dwell_ms": ms, "clear_ms": 3000})
    response = request_rois("PUT", camera_id, json=payload)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PARAMETER"
    assert response.json()["error"]["message"]
    query.assert_not_awaited()
    app.state.roi_publisher.notify.assert_not_called()


@pytest.mark.parametrize("schedule,path", [
    ("invalid", "schedule:"),
    ({}, "schedule.windows"),
    ({"tz": "Nowhere/Zone", "windows": [{"days": [1], "start": "22:00", "end": "07:00"}]},
     "schedule.tz"),
    ({"tz": "Asia/Seoul", "windows": [{"days": [8], "start": "22:00", "end": "07:00"}]},
     "schedule.windows.0.days.0"),
])
@pytest.mark.parametrize("rule", [
    {"type": "intrusion", "min_ms": 500, "clear_ms": 2000},
    {"type": "leaving", "requires": "intrusion", "lookback_ms": 600000},
])
def test_invalid_schedule_reports_path(query, payload, rule, schedule, path):
    payload["rois"][1]["rules"] = [{**rule, "schedule": schedule}]
    response = request_rois("PUT", "cam1", json=payload)
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "INVALID_PARAMETER"
    assert f"rois.1.rules.0.{path}" in error["message"]
    query.assert_not_awaited()


@pytest.mark.parametrize("rule_type", ["future", "intruson", "FALL", "fall "])
def test_unknown_rule_rejects_entire_save(query, payload, rule_type):
    payload["rois"][1]["rules"].append({"type": rule_type, "min_ms": 500, "clear_ms": 2000})
    response = request_rois("PUT", "cam1", json=payload)
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "INVALID_PARAMETER"
    assert "rois.1.rules.1.type" in error["message"]
    query.assert_not_awaited()


@pytest.mark.parametrize("target,source", [(0, 0), (0, 1), (1, 0), (1, 1)])
def test_invalid_rule_combination_skips_db(query, payload, target, source):
    rois = payload["rois"]
    rois[target]["rules"].append(rois[source]["rules"][0])
    response = request_rois("PUT", "cam1", json=payload)
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "INVALID_PARAMETER"
    assert f"rois.{target}" in error["message"]
    query.assert_not_awaited()


def test_missing_rule_type_reports_field(query, payload):
    del payload["rois"][0]["rules"][0]["type"]
    response = request_rois("PUT", "cam1", json=payload)
    assert response.status_code == 400
    assert "rois.0.rules.0.type" in response.json()["error"]["message"]
    query.assert_not_awaited()


def test_rule_openapi_discriminator():
    schemas = app.openapi()["components"]["schemas"]
    items = schemas["RoiRequest"]["properties"]["rules"]["items"]
    assert items["discriminator"]["propertyName"] == "type"
    mapping = items["discriminator"]["mapping"]
    assert set(mapping) == {"intrusion", "loitering", "leaving", "fall"}
    assert {item["$ref"] for item in items["oneOf"]} == set(mapping.values())
    fall = schemas[mapping["fall"].split("/")[-1]]
    assert set(fall["required"]) == {"type", "aspect_ratio_min", "hold_ms", "clear_ms"}


@pytest.mark.parametrize("row,status,code", [
    (None, 404, "CAMERA_NOT_FOUND"),
    (SimpleNamespace(roi_config={"config_version": 1}), 409, "CONFIG_CONFLICT"),
])
def test_save_rejected_without_update(query, payload, row, status, code):
    query.return_value.one_or_none.return_value = row
    response = request_rois("PUT", "cam1", json=payload)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["message"]
    query.assert_awaited_once()
    assert query.await_args.args[0].is_select
    app.state.roi_publisher.notify.assert_not_called()
