"""W-03 조회 전용 R-01 mock (DB·MQTT 불필요)."""

import asyncio

import httpx
import pytest

from app.mock import app


def request(camera_id, method="GET"):
    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, f"/api/v1/cameras/{camera_id}/rois")

    return asyncio.run(run())


def test_cam1_has_web_event_roi_and_full_frame():
    response = request("cam1")
    assert response.status_code == 200
    body = response.json()
    assert body["camera_id"] == "cam1"
    assert body["config_version"] == 1 and body["updated_at"] > 0
    assert body["applied"] is None
    assert body["common"] == {"track_lost_ms": 1500, "cooldown_ms": 10000}
    assert "min_conf" not in response.text
    rois = {roi["roi_id"]: roi for roi in body["rois"]}
    assert set(rois) == {"roi-store", "roi-entrance", "roi-full"}
    store = rois["roi-store"]
    assert store["name"] == "매장 내부" and store["enabled"]
    assert {rule["type"] for rule in store["rules"]} == {"intrusion", "loitering"}
    assert len(store["polygon"]) >= 3
    assert all(0 <= x <= 1 and 0 <= y <= 1 for x, y in store["polygon"])


def test_cam2_before_first_save():
    body = request("cam2").json()
    assert body["camera_id"] == "cam2"
    assert body["config_version"] is body["updated_at"] is body["common"] is body["applied"] is None
    (roi,) = body["rois"]
    assert roi["roi_id"] == "roi-full"
    assert roi["polygon"] == [[0, 0], [1, 0], [1, 1], [0, 1]]
    assert roi["rules"][0]["type"] == "fall"


@pytest.mark.parametrize("camera_id, method, status, code", [
    ("Bad_Id", "GET", 400, "INVALID_PARAMETER"),
    ("cam99", "GET", 404, "CAMERA_NOT_FOUND"),
    ("cam1", "PUT", 405, "METHOD_NOT_ALLOWED"),
])
def test_mock_errors(camera_id, method, status, code):
    response = request(camera_id, method)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert response.json()["error"]["message"]
