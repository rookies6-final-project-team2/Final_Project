"""근거 프레임 주소·파일 (app/snapshots.py, GET /api/v1/snapshots). DB 없이 돈다."""

import httpx
import pytest

from app.main import app
from app.snapshots import SnapshotSettings, snapshot_ref, with_url

EVENT_ID = "3f1c2a9e-6b1d-4c3e-9a51-2d7c0f8e4b11"
PATH = f"cam1/{EVENT_ID}.jpg"


def test_settings_from_env(monkeypatch):
    monkeypatch.delenv("SNAPSHOT_DIR", raising=False)
    monkeypatch.delenv("SNAPSHOT_BASE_URL", raising=False)
    s = SnapshotSettings.from_env()
    assert (s.directory, s.base_url) == (None, "/api/v1/snapshots")
    monkeypatch.setenv("SNAPSHOT_DIR", "/snapshots")
    monkeypatch.setenv("SNAPSHOT_BASE_URL", "https://example.test/snap/")
    s = SnapshotSettings.from_env()
    assert str(s.directory) == "/snapshots" and s.snapshot_url(PATH) == f"https://example.test/snap/{PATH}"


@pytest.mark.parametrize(
    "vlm_input, expected",
    [
        ({"snapshot": {"ts": 5, "path": PATH}, "bbox": [0, 0, 1, 1]}, {"ts": 5, "path": PATH}),
        ({"snapshot": None}, None),
        (None, None),
        ({"snapshot": {"ts": 5, "path": "../etc/passwd"}}, None),
        ({"snapshot": {"ts": 5, "path": f"CAM1/{EVENT_ID}.jpg"}}, None),
        ({"snapshot": {"ts": "5", "path": PATH}}, None),
    ],
)
def test_snapshot_ref(vlm_input, expected):
    assert snapshot_ref(vlm_input) == expected


def test_with_url():
    s = SnapshotSettings(None, "/api/v1/snapshots")
    assert with_url(None, s) is None
    assert with_url({"ts": 5, "path": PATH, "track_id": 7}, s) == {
        "ts": 5, "track_id": 7, "url": f"/api/v1/snapshots/{PATH}",
    }  # fmt: skip


def test_file_for_rejects_bad_names(tmp_path):
    (tmp_path / "cam1").mkdir()
    (tmp_path / "cam1" / f"{EVENT_ID}.jpg").write_bytes(b"x")
    s = SnapshotSettings(tmp_path, "/api/v1/snapshots")
    assert s.file_for("cam1", f"{EVENT_ID}.jpg") == (tmp_path / "cam1" / f"{EVENT_ID}.jpg").resolve()
    assert s.file_for("cam1", "other.jpg") is None
    assert s.file_for("..", f"{EVENT_ID}.jpg") is None
    assert s.file_for("cam2", f"{EVENT_ID}.jpg") is None  # 없는 파일
    assert SnapshotSettings(None, "/x").file_for("cam1", f"{EVENT_ID}.jpg") is None


async def _get(path):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        return await client.get(path)


def test_route_serves_jpeg_and_404(tmp_path, monkeypatch):
    (tmp_path / "cam1").mkdir()
    (tmp_path / "cam1" / f"{EVENT_ID}.jpg").write_bytes(b"\xff\xd8jpeg")
    monkeypatch.setattr(app.state, "snapshot_settings", SnapshotSettings(tmp_path, "/api/v1/snapshots"), raising=False)
    import asyncio

    res = asyncio.run(_get(f"/api/v1/snapshots/{PATH}"))
    assert (res.status_code, res.headers["content-type"], res.content) == (200, "image/jpeg", b"\xff\xd8jpeg")
    res = asyncio.run(_get(f"/api/v1/snapshots/cam1/{'0' * 8}-0000-4000-8000-000000000000.jpg"))
    assert (res.status_code, res.json()["error"]["code"]) == (404, "SNAPSHOT_NOT_FOUND")
    res = asyncio.run(_get("/api/v1/snapshots/cam1/..%2F..%2Fetc%2Fpasswd"))
    assert res.status_code == 404
