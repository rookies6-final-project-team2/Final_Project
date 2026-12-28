"""기존 로컬 app DB와 Mosquitto에서 임시 카메라의 R-02 발행·복구를 검증한다."""

import asyncio
import json
import os
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock
from uuid import uuid4

import aiomqtt
import pytest
from sqlalchemy.engine import make_url
from starlette.datastructures import State

from app import main
from app.mqtt import publisher, subscriber
from app.query.cameras import get_saved_roi_config, list_saved_camera_ids
from app.roi_defaults import default_roi_config
from tests.test_rois_db import payload, temporary_cameras, url

HOST = os.getenv("TEST_MQTT_HOST")
pytestmark = pytest.mark.skipif(
    not HOST or not os.getenv("DATABASE_URL"),
    reason="로컬 DATABASE_URL과 TEST_MQTT_HOST가 필요합니다.",
)


def mqtt_client(identifier=None):
    """테스트 연결은 종료 후 세션과 구독을 남기지 않는다."""
    return aiomqtt.Client(
        HOST, 1883, identifier=identifier or f"roi-{uuid4().hex[:16]}",
        protocol=aiomqtt.ProtocolVersion.V311, clean_session=True, timeout=5,
    )


async def retained(topic):
    """매번 새 구독자로 접속해 브로커에 남은 설정을 확인한다."""
    async with mqtt_client() as reader:
        await reader.subscribe(topic, qos=1)
        try:
            message = await asyncio.wait_for(anext(aiter(reader.messages)), 1)
        except TimeoutError:
            return None
        assert str(message.topic) == topic and message.retain and message.qos == 1
        return json.loads(message.payload)


async def save(api, camera_id, version, cooldown):
    """저장 성공과 웹 응답을 확인하고 DB에 있어야 할 원본을 반환한다."""
    body = payload(version, cooldown)
    rule = body["rois"][0]["rules"][0]
    rule["options"] = {"label": "야간"}
    rule["schedule"] = {
        "tz": "Asia/Seoul", "windows": [{"days": [1], "start": "22:00", "end": "07:00"}],
    }
    response = await api.put(url(camera_id), json=body)
    assert response.status_code == 200
    saved = response.json()
    expected = {**body, "config_version": (version or 0) + 1, "updated_at": saved["updated_at"]}
    assert saved == {"camera_id": camera_id, **expected, "applied": None}
    return expected


async def exercise_recovery(monkeypatch, api, engine, camera_id):
    """같은 테스트 연결만 끊고 재접속과 백엔드 재기동을 구분해 확인한다."""
    topic = f"cctv/{camera_id}/config/roi"
    client_id = f"roi-{camera_id}"
    online = asyncio.Event()
    online.set()
    disconnected = asyncio.Event()
    scanned = asyncio.Event()
    published = asyncio.Queue()
    blocked = []
    publish = aiomqtt.Client.publish

    async def only_test_camera(conn):
        """실제 복구 목록에서 테스트 ID만 허용한다."""
        ids = await list_saved_camera_ids(conn)
        scanned.set()
        return [key for key in ids if key == camera_id]

    async def guarded_publish(client, target, data, *, qos, retain):
        """복구 목록 필터와 별개로 전송 직전에도 다른 토픽을 차단한다."""
        if target != topic or qos != 1 or retain is not True:
            blocked.append(target)
            raise AssertionError("허용되지 않은 MQTT 발행")
        await publish(client, target, data, qos=qos, retain=retain)
        if data:
            published.put_nowait(json.loads(data))

    @asynccontextmanager
    async def connect(settings):
        """테스트 세션만 재접속을 보류해 장애 중 연속 저장을 재현한다."""
        await online.wait()
        try:
            async with mqtt_client(client_id) as client:
                yield client
        finally:
            disconnected.set()

    async def check(expected):
        """PUBACK 이후 새 구독자의 전체 메시지와 별도 DB 연결의 원본을 비교한다."""
        message = {
            **expected, "schema_version": "1.0", "camera_id": camera_id,
            "common": {**expected["common"], "min_conf": 0.10},
        }
        assert await asyncio.wait_for(published.get(), 10) == message
        assert await retained(topic) == message
        async with engine.connect() as conn:
            assert await get_saved_roi_config(conn, camera_id) == expected

    async def clear_retained():
        """이번 테스트가 만든 토픽의 retained만 제거한다."""
        async with mqtt_client() as client:
            await client.publish(topic, b"", qos=1, retain=True)
        assert await retained(topic) is None

    async def disconnect():
        """같은 전용 ID로 접속해 이 테스트의 기존 연결만 끊는다."""
        disconnected.clear()
        online.clear()
        async with mqtt_client(client_id):
            await asyncio.wait_for(disconnected.wait(), 5)

    monkeypatch.setenv("MQTT_HOST", HOST)
    monkeypatch.setenv("MQTT_CLIENT_ID", client_id)
    monkeypatch.setenv("ROI_MIN_CONF", "0.10")
    monkeypatch.setenv("ROI_MIN_CONF_OVERRIDES", "{}")
    monkeypatch.setattr(publisher, "list_saved_camera_ids", only_test_camera)
    monkeypatch.setattr(aiomqtt.Client, "publish", guarded_publish)
    monkeypatch.setattr(subscriber, "make_client", connect)
    monkeypatch.setattr(subscriber, "SUBSCRIPTIONS", [(f"test/{camera_id}/events", 1)])
    monkeypatch.setattr(main, "run_cleanup", AsyncMock())  # 공용 DB의 만료 프레임 삭제 방지

    assert await retained(topic) is None
    try:
        async with main.lifespan(main.app):
            await asyncio.wait_for(scanned.wait(), 5)
            assert await retained(topic) is None
            assert published.empty()
            await check(await save(api, camera_id, None, 10000))
            second = await save(api, camera_id, 1, 9000)
            await check(second)

            await disconnect()
            await save(api, camera_id, 2, 8000)
            latest = await save(api, camera_id, 3, 7000)
            assert (await retained(topic))["config_version"] == second["config_version"]
            online.set()
            await check(latest)

            # 대기 알림이 없는 상태에서도 재접속하면 DB에서 복구해야 한다.
            await disconnect()
            await clear_retained()
            online.set()
            await check(latest)

        await clear_retained()
        async with main.lifespan(main.app):
            await check(latest)
    finally:
        await clear_retained()
        assert not blocked


def test_roi_mqtt_recovery(monkeypatch):
    """로컬 Docker 서비스에 한해 임시 카메라·토픽을 만들고 종료 시 정리한다."""
    db = make_url(os.environ["DATABASE_URL"])
    if HOST not in ("127.0.0.1", "localhost") or db.host not in ("127.0.0.1", "localhost"):
        pytest.fail("로컬 DB와 MQTT 주소만 허용합니다.")
    if db.database != "app" or db.port not in (None, 5432):
        pytest.fail("기존 로컬 PostgreSQL 5432의 app DB만 허용합니다.")
    monkeypatch.setattr(main.app, "state", State())

    async def run():
        async with temporary_cameras(monkeypatch, default_roi_config()) as (api, engine, ids):
            print(f"ROI MQTT 테스트 임시 카메라: {ids[0]}", flush=True)
            await exercise_recovery(monkeypatch, api, engine, ids[0])

    # Windows에서도 aiomqtt가 소켓 reader를 등록할 수 있도록 이 테스트에만 적용한다.
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(run())
