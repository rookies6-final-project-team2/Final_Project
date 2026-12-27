"""구독·발행이 연결을 공유할 때 events 처리와 작업 수명을 검증한다."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call

import aiomqtt
import pytest

from app.config import MqttSettings, RoiSettings
from app.mqtt import publisher, subscriber
from app.roi_defaults import default_roi_config

SETTINGS = MqttSettings("broker", 1883, "backend-test", None, None, None)
TOPIC = "cctv/cam1/events"


def client_stub():
    """연결 종료 후 이미 수신한 메시지까지 전달하는 aiomqtt 연결 대역이다."""
    queue = asyncio.Queue()
    client = MagicMock()
    client.__aenter__.return_value = client
    client.subscribe = AsyncMock()
    client.publish = AsyncMock()
    client.closed = asyncio.Event()

    async def messages():
        while (payload := await queue.get()) is not None:
            yield SimpleNamespace(topic=TOPIC, payload=payload)
        raise aiomqtt.MqttError("disconnected")

    async def close(*args):
        client.closed.set()
        queue.put_nowait(None)

    client.messages = messages()
    client.receive = queue.put_nowait
    client.__aexit__.side_effect = close
    return client


def test_persistent_event_subscription(monkeypatch):
    """고정 ID와 세션 유지, events QoS 1을 확인한다."""
    factory = MagicMock()
    monkeypatch.setattr(aiomqtt, "Client", factory)
    subscriber.make_client(SETTINGS)
    options = factory.call_args.kwargs
    assert options["identifier"] == SETTINGS.client_id
    assert options["clean_session"] is False
    assert options["protocol"] == aiomqtt.ProtocolVersion.V311
    assert subscriber.SUBSCRIPTIONS == [
        ("cctv/+/detections", 0), ("cctv/+/events", 1), ("cctv/+/status", 1),
    ]


def test_existing_subscriber_without_publisher(monkeypatch):
    """발행기를 전달하지 않는 기존 호출도 같은 순서로 events를 처리한다."""
    async def run():
        client = client_stub()
        factory = MagicMock(return_value=client)
        monkeypatch.setattr(subscriber, "make_client", factory)
        ingestor = AsyncMock()
        client.receive(b"start")
        client.receive(b"end")
        client.receive(None)
        task = asyncio.create_task(subscriber.run_subscriber(SETTINGS, ingestor))
        await asyncio.wait_for(client.closed.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        factory.assert_called_once_with(SETTINGS)
        client.publish.assert_not_awaited()
        assert ingestor.handle.await_args_list == [call(TOPIC, b"start"), call(TOPIC, b"end")]

    asyncio.run(run())


def test_events_continue_during_publish_and_reconnect(monkeypatch):
    """PUBACK 대기 중 events를 처리하고 연결이 끊기면 새 client로 최신값을 발행한다."""
    async def run():
        first, second = client_stub(), client_stub()
        factory = MagicMock(side_effect=[first, second])
        monkeypatch.setattr(subscriber, "make_client", factory)
        config = default_roi_config() | {
            "config_version": 1, "updated_at": 1000,
            "common": {"track_lost_ms": 1500, "cooldown_ms": 10000},
        }
        read = AsyncMock(side_effect=[config, config | {"config_version": 2, "updated_at": 2000}])
        monkeypatch.setattr(publisher, "get_saved_roi_config", read)
        monkeypatch.setattr(publisher, "list_saved_camera_ids", AsyncMock(return_value=[]))
        service = publisher.RoiPublisher(MagicMock(), RoiSettings(0.10, {}))
        service.notify("cam1")
        ingestor = AsyncMock()
        received = asyncio.Event()
        cancelled = asyncio.Event()
        published = asyncio.Event()

        async def block(*args, **kwargs):
            first.receive(bytearray(b"start"))
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        async def handle(topic, payload):
            received.set()

        async def publish(*args, **kwargs):
            assert cancelled.is_set() and first.closed.is_set()
            published.set()

        first.publish.side_effect = block
        second.publish.side_effect = publish
        ingestor.handle.side_effect = handle
        task = asyncio.create_task(subscriber.run_subscriber(SETTINGS, ingestor, 0, publisher=service))
        await asyncio.wait_for(received.wait(), 1)
        first.receive(None)
        await asyncio.wait_for(published.wait(), 1)
        received.clear()
        second.receive("end")
        await asyncio.wait_for(received.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert second.closed.is_set()
        assert factory.call_count == 2
        for client in (first, second):
            client.subscribe.assert_awaited_once_with(subscriber.SUBSCRIPTIONS)
            client.publish.assert_awaited_once()
        assert json.loads(second.publish.await_args.args[1])["config_version"] == 2
        ingestor.load_cameras.assert_awaited_once()
        assert ingestor.handle.await_args_list == [call(TOPIC, b"start"), call(TOPIC, b"end")]

    asyncio.run(run())


def test_restore_on_first_connection_and_reconnect(monkeypatch):
    """저장 알림이 없어도 매 연결마다 동일한 DB 버전과 시각을 재발행한다."""
    async def run():
        first, second = client_stub(), client_stub()
        monkeypatch.setattr(subscriber, "make_client", MagicMock(side_effect=[first, second]))
        config = default_roi_config() | {
            "config_version": 3, "updated_at": 12345,
            "common": {"track_lost_ms": 1500, "cooldown_ms": 10000},
        }
        listing = AsyncMock(return_value=["cam1"])
        read = AsyncMock(return_value=config)
        monkeypatch.setattr(publisher, "list_saved_camera_ids", listing)
        monkeypatch.setattr(publisher, "get_saved_roi_config", read)
        service = publisher.RoiPublisher(MagicMock(), RoiSettings(0.10, {}))
        restored = asyncio.Event()
        first.publish.side_effect = lambda *args, **kwargs: first.receive(None)
        second.publish.side_effect = lambda *args, **kwargs: restored.set()
        task = asyncio.create_task(subscriber.run_subscriber(SETTINGS, AsyncMock(), 0, publisher=service))
        await asyncio.wait_for(restored.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert listing.await_count == read.await_count == 2
        for client in (first, second):
            client.publish.assert_awaited_once_with(
                "cctv/cam1/config/roi", publisher.build_roi_message("cam1", config, 0.10),
                qos=1, retain=True,
            )
        assert config["config_version"] == 3 and config["updated_at"] == 12345

    asyncio.run(run())


@pytest.mark.parametrize("crash", [True, False])
def test_sender_exit_finishes_received_events(monkeypatch, caplog, crash):
    """발행기가 예외 또는 정상 반환으로 멈춰도 수신한 events를 저장한 뒤 재접속한다."""
    async def run():
        first, second = client_stub(), client_stub()
        factory = MagicMock(side_effect=[first, second])
        monkeypatch.setattr(subscriber, "make_client", factory)
        started = asyncio.Event()
        restarted = asyncio.Event()
        stopped = asyncio.Event()
        saved = []
        ingestor = AsyncMock()
        service = AsyncMock()

        async def handle(topic, payload):
            started.set()
            await first.closed.wait()
            saved.append(payload)

        async def send(client):
            if client is first:
                await started.wait()
                if crash:
                    raise RuntimeError("sender failed")
                return
            assert saved == [b"start", b"update"]
            restarted.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        ingestor.handle.side_effect = handle
        service.run.side_effect = send
        first.receive(b"start")
        first.receive(b"update")
        task = asyncio.create_task(subscriber.run_subscriber(SETTINGS, ingestor, 0, publisher=service))
        await asyncio.wait_for(restarted.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert stopped.is_set()
        assert factory.call_count == 2
        assert service.run.await_args_list == [call(first), call(second)]

    asyncio.run(run())
    assert ("sender failed" if crash else "조기 종료") in caplog.text
