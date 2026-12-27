"""DB·브로커 대역으로 ROI 원본 조회, 발행과 재시도를 검증한다."""

import asyncio
import json
import logging
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import aiomqtt
import pytest
from sqlalchemy.exc import TimeoutError as PoolTimeout

from app.config import RoiSettings
from app.mqtt import publisher
from app.query.cameras import get_roi_config, get_saved_roi_config, list_saved_camera_ids
from app.roi_defaults import default_roi_config


def saved(version=1):
    """R-02가 저장한 전체 화면 설정을 만든다."""
    return {
        **default_roi_config(),
        "config_version": version, "updated_at": 1795445000000 + version,
        "common": {"track_lost_ms": 1500, "cooldown_ms": 10000},
    }


def test_message_preserves_saved_config():
    """서버 전용 필드는 제외하고 추가 규칙과 스케줄은 원본 그대로 유지한다."""
    config = saved()
    config.update(applied=None, config_source="db")
    rule = config["rois"][0]["rules"][0]
    rule["extra"] = {"mode": "야간"}
    rule["schedule"] = {
        "tz": "Asia/Seoul", "windows": [{"days": [1, 2], "start": "22:00", "end": "07:00"}],
    }
    before = deepcopy(config)
    payload = publisher.build_roi_message("cam1", config, 0.25)
    assert config == before
    assert "야간".encode() in payload
    assert json.loads(payload) == {
        "schema_version": "1.0", "camera_id": "cam1",
        "config_version": 1, "updated_at": config["updated_at"],
        "common": {**config["common"], "min_conf": 0.25},
        "rois": config["rois"],
    }


def test_raw_query_does_not_apply_web_defaults():
    """원본의 누락과 웹 조회용 빈 목록을 구분하고 복구 목록은 ID만 반환한다."""
    conn = MagicMock()
    conn.execute = AsyncMock(return_value=MagicMock())
    result = conn.execute.return_value
    result.one_or_none.return_value = None
    assert asyncio.run(get_saved_roi_config(conn, "cam1")) is None
    config = saved()
    del config["rois"]
    result.one_or_none.return_value = SimpleNamespace(roi_config=config)
    assert "rois" not in asyncio.run(get_saved_roi_config(conn, "cam1"))
    assert asyncio.run(get_roi_config(conn, "cam1"))["rois"] == []
    result.scalars.return_value = ["cam1", "cam3"]
    assert asyncio.run(list_saved_camera_ids(conn)) == ["cam1", "cam3"]


@pytest.fixture
def worker(monkeypatch):
    """실제 발행 루프에 조회·발행 대역을 연결한다."""
    read = AsyncMock(return_value=saved())
    monkeypatch.setattr(publisher, "get_saved_roi_config", read)
    monkeypatch.setattr(publisher, "list_saved_camera_ids", AsyncMock(return_value=[]))
    service = publisher.RoiPublisher(MagicMock(), RoiSettings(0.10, {"cam1": 0.25}))
    return service, read, AsyncMock()


def test_restore_retries_without_blocking_notifications(worker, monkeypatch, caplog):
    """목록 조회 재시도 중에도 저장 알림을 처리하고, 알림이 없던 설정까지 복구한다."""
    service, read, client = worker
    monkeypatch.setattr(publisher, "RETRY_INTERVAL", 0.01)
    listing = AsyncMock(side_effect=[OSError("db"), OSError("db"), ["cam2"]])
    monkeypatch.setattr(publisher, "list_saved_camera_ids", listing)
    done = asyncio.Event()
    attempts = []

    async def publish(topic, payload, **kwargs):
        attempts.append((topic, listing.await_count))
        if len(attempts) == 2:
            done.set()

    async def run():
        service.notify("cam1")
        client.publish.side_effect = publish
        task = asyncio.create_task(service.run(client))
        await asyncio.wait_for(done.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    with caplog.at_level(logging.INFO):
        asyncio.run(run())
    assert attempts == [("cctv/cam1/config/roi", 1), ("cctv/cam2/config/roi", 3)]
    assert caplog.text.count("복구 목록 조회 재시도") == 1
    assert "복구 목록 조회 성공" in caplog.text


@pytest.mark.parametrize("changes", [
    {"rois": None}, {"rois": []}, {"rois": [{}]}, {"common": None}, {"common": {}},
    {"config_version": False}, {"updated_at": None}, {"updated_at": -1},
])
def test_damaged_config_is_skipped(worker, changes, caplog):
    """손상된 버전은 재발행하지 않고 다음 정상 저장부터 복구한다."""
    service, read, client = worker
    read.side_effect = [saved() | changes, saved(2)]
    with caplog.at_level(logging.INFO):
        assert not asyncio.run(service._publish_one(client, "cam1"))
        client.publish.assert_not_awaited()
        assert "camera_id=cam1 version=" in caplog.text
        assert "저장 설정 손상" in caplog.text
        assert not asyncio.run(service._publish_one(client, "cam1"))
    assert "복구 camera_id=cam1 version=2" in caplog.text


def test_skips_seeds_and_isolates_errors(worker, caplog):
    """미등록·시드·누락·예상 밖 오류가 있어도 다음 카메라는 발행한다."""
    service, read, client = worker
    missing = saved()
    del missing["rois"]
    read.side_effect = [None, default_roi_config(), missing, RuntimeError("query"), saved()]
    with caplog.at_level(logging.DEBUG):
        for _ in range(5):
            assert not asyncio.run(service._publish_one(client, "cam2"))
    assert caplog.text.count("시드 생략") == 2
    assert "저장 설정 손상" in caplog.text
    assert any(r.levelno == logging.ERROR and r.exc_info for r in caplog.records)
    client.publish.assert_awaited_once()
    assert json.loads(client.publish.await_args.args[1])["common"]["min_conf"] == 0.10


def test_notify_during_publish(worker):
    """발행 중 같은 ID를 두 번 등록해도 최신 버전을 한 번 더 읽어 보낸다."""
    service, read, client = worker
    read.side_effect = [saved(), saved(3)]
    done = asyncio.Event()

    async def publish(topic, payload, *, qos, retain):
        if json.loads(payload)["config_version"] == 1:
            service.notify("cam1")
            service.notify("cam1")
        else:
            done.set()

    async def run():
        client.publish.side_effect = publish
        service.notify("cam1")
        task = asyncio.create_task(service.run(client))
        await asyncio.wait_for(done.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
    assert read.await_count == 2
    assert client.publish.await_count == 2
    for call, version in zip(client.publish.await_args_list, [1, 3]):
        assert call.args[0] == "cctv/cam1/config/roi"
        assert call.kwargs == {"qos": 1, "retain": True}
        assert call.args[1] == publisher.build_roi_message("cam1", saved(version), 0.25)


def test_timeout_retries_latest_without_blocking_other_camera(worker, monkeypatch, caplog):
    """타임아웃 뒤 재시도 대기 중인 카메라보다 새 카메라를 먼저 처리한다."""
    service, read, client = worker
    monkeypatch.setattr(publisher, "PUBLISH_TIMEOUT", 0.01)
    monkeypatch.setattr(publisher, "RETRY_INTERVAL", 0.05)
    read.side_effect = [saved(), saved(), saved(2)]
    done = asyncio.Event()
    timed_out = asyncio.Event()
    sent = []

    async def publish(topic, payload, **kwargs):
        message = json.loads(payload)
        sent.append((message["camera_id"], message["config_version"]))
        if len(sent) == 1:
            try:
                await asyncio.Event().wait()
            finally:
                timed_out.set()
        if len(sent) == 3:
            done.set()

    async def run():
        client.publish.side_effect = publish
        service.notify("cam1")
        task = asyncio.create_task(service.run(client))
        await asyncio.wait_for(timed_out.wait(), 1)
        service.notify("cam2")
        await asyncio.wait_for(done.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    with caplog.at_level(logging.INFO):
        asyncio.run(run())
    assert sent == [("cam1", 1), ("cam2", 1), ("cam1", 2)]
    assert "TimeoutError" in caplog.text
    assert "복구 camera_id=cam1 version=2" in caplog.text


@pytest.mark.parametrize("db_error", [OSError("db"), PoolTimeout("pool")])
def test_failure_logs_reset_after_recovery(worker, caplog, db_error):
    """조회·발행 장애가 바뀌거나 복구 후 재발하면 경고를 다시 남긴다."""
    service, read, client = worker
    read.side_effect = [db_error, db_error, saved(), saved(), saved(), saved()]
    failure = aiomqtt.MqttError("publish")
    client.publish.side_effect = [failure, failure, None, failure]
    with caplog.at_level(logging.INFO):
        retry = [asyncio.run(service._publish_one(client, "cam1")) for _ in range(6)]
    assert retry == [True, True, True, True, False, True]
    assert caplog.text.count("version=None 발행 재시도") == 1
    assert caplog.text.count("version=1 발행 재시도") == 2
    assert "복구 camera_id=cam1 version=1" in caplog.text
