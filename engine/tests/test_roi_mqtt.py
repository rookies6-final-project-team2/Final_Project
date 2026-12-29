"""로컬 app DB · Mosquitto에서 R-02 → 엔진 판정 → status 저장 → R-01 재조회를 확인한다.

저장소 루트에서 DATABASE_URL과 TEST_MQTT_HOST를 지정하고 backend 가상환경으로
python -m pytest engine/tests/test_roi_mqtt.py -q -s 실행. 별도 DB나 백엔드 서버를 띄우지 않는다.
"""
import asyncio
import json
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import app
from app import mqtt_publisher
from app.pipeline import CameraPipeline, load_roi_setup

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "docs/interface/samples"
HOST = os.getenv("TEST_MQTT_HOST")
pytestmark = pytest.mark.skipif(
    not HOST or not os.getenv("DATABASE_URL"), reason="로컬 DATABASE_URL과 TEST_MQTT_HOST 필요"
)


async def wait_for(condition):
    async with asyncio.timeout(10):
        while not condition():
            await asyncio.sleep(0.01)


def demo_file(tmp_path, name, camera_id):
    config = json.loads((SAMPLES / name).read_text(encoding="utf-8"))
    config["camera_id"] = camera_id
    path = tmp_path / name
    path.write_text(json.dumps(config), encoding="utf-8")
    return path


def save_body(path):
    config = json.loads(path.read_text(encoding="utf-8"))
    return {
        "config_version": None,
        "common": {key: config["common"][key] for key in ("track_lost_ms", "cooldown_ms")},
        "rois": config["rois"],
    }


def process_frame(objects, seq, ts, ts_source):
    """모델과 영상만 대체한다. bbox와 track_id는 판정 모듈 입력 형식이다."""
    return dict(frame_seq=seq, ts=ts, ts_source=ts_source, width=1280, height=720, objects=objects)


@asynccontextmanager
async def running_camera(camera_id, path):
    pub = mqtt_publisher.MqttPublisher(camera_id, mqtt_publisher.MqttSettings(host=HOST))
    adapter = SimpleNamespace(process_frame=process_frame, last_infer_ms=1, conf=0.10)
    pipe = CameraPipeline(camera_id, "test", adapter, pub, load_roi_setup(camera_id, path), "test", "test")
    # 실제 설정 수신과 판정 경로를 유지하고 이벤트는 프로세스 안에서 비교한다.
    events = []
    pub.publish_event = events.append
    try:
        pub.start(on_roi_config=pipe.submit_roi_config)
        pipe.start()
        await wait_for(lambda: pub.connected)
        yield pipe, events
    finally:
        pipe.stop()
        pipe.close()


async def check_demo(camera, source, version, start, *, night=False, moved=False):
    """새 판정 주기마다 같은 합성 입력으로 영역별 이벤트 종류와 시작 시간을 비교한다."""
    pipe, events = camera
    assert (pipe.config_source, pipe.config_version) == (source, version)
    first = len(events)
    # 대문 앞은 30초, 문턱은 마지막 500ms만 체류한다. 골목 행인은 판정 대상이 아니다.
    tracks = [
        (1, 0, [0.62, 0.40, 0.68, 0.602]),
        (2, 29500, [0.55, 0.30, 0.60, 0.50]),
        (3, 0, [0.30, 0.10, 0.34, 0.27]),
        (4, 28000, [0.40, 0.55, 0.52, 0.62]),
    ]
    for ms in range(0, 30001, 500):
        objects = [{"track_id": tid, "class": "person", "conf": 0.9, "bbox": bbox}
                   for tid, entered, bbox in tracks if ms >= entered]
        ts = start + ms
        pipe.submit(SimpleNamespace(bgr=objects, frame_seq=ts, ts=ts, ts_source="ntp", recv_ts=ts))
        await wait_for(lambda: pipe.last_processed_ts == ts)
    expected = [(4, "roi-full", "fall", 2000)]
    if not night:
        expected.append((1, "roi-front", "loitering", 30000))
        if not moved:
            expected.append((2, "roi-door", "intrusion", 500))
    await wait_for(lambda: pipe.status_message("online")["active_events"] == len(expected))
    starts = events[first:]
    assert all(e["state"] == "start" and e["ts"] == start + 30000 for e in starts)
    assert {(e["config_source"], e["config_version"]) for e in starts} == {(source, version)}
    assert sorted((e["track_id"], e["roi_id"], e["type"], e["duration_ms"]) for e in starts) == sorted(expected)
    return starts


async def check_transition(camera, starts, source, version):
    """직전 판정으로 시작한 이벤트가 이전 설정의 정보로 한 번씩 닫혀야 한다."""
    pipe, events = camera
    offset = events.index(starts[-1]) + 1
    await wait_for(lambda: (pipe.config_source, pipe.config_version) == (source, version))
    await wait_for(lambda: len(events) >= offset + len(starts))
    ended = events[offset:]
    assert [e["event_id"] for e in ended] == [e["event_id"] for e in starts]
    for start, end in zip(starts, ended):
        assert end["end_reason"] == "config_changed"
        assert (end["config_source"], end["config_version"]) == (start["config_source"], start["config_version"])


async def exercise(api, client, ids, tmp_path, mqtt_client, retained, url, ingestor):
    front, night = ids
    path = demo_file(tmp_path, "roi_cam1_trespass03.json", front)
    night_path = demo_file(tmp_path, "roi_cam2_fall_night.json", night)
    topic = f"cctv/{front}/config/roi"
    t0 = 1795445016123

    async def save(camera_id, body, applied):
        assert camera_id in ids
        response = await api.put(url(camera_id), json=body)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["config_version"] == (body["config_version"] or 0) + 1
        # 새 status를 받기 전에는 PUT과 GET 모두 직전 엔진 보고값을 유지한다.
        assert result["applied"] == applied
        assert (await api.get(url(camera_id))).json() == result
        assert result["common"] == body["common"] and result["rois"] == body["rois"]
        return result["config_version"]

    async def check_applied(pipe, saved_version, expected):
        """격리 토픽에서 받은 새 status만 백엔드에 전달하고 별도 요청으로 확인한다."""
        camera_id = pipe.camera_id
        assert camera_id in ids
        status_topic = f"test/{camera_id}/status"
        async with mqtt_client() as reader:
            await reader.subscribe(status_topic, qos=1)
            sent = pipe.tick("online")
            assert sent is not None
            async with asyncio.timeout(5):
                messages = aiter(reader.messages)
                message = await anext(messages)
                while message.retain:  # 구독 직후 전달되는 이전 status는 제외
                    message = await anext(messages)
            assert str(message.topic) == status_topic and message.qos == 1
            assert json.loads(message.payload) == sent
        # 기존 백엔드가 구독하는 cctv 토픽에는 발행하지 않는다.
        assert await ingestor.handle(f"cctv/{camera_id}/status", message.payload) == "status_saved"
        response = await api.get(url(camera_id))
        assert response.status_code == 200
        result = response.json()
        assert result["config_version"] == saved_version
        assert result["applied"] == expected

    file_v4 = {"config_source": "file", "config_version": 4}
    file_v1 = {"config_source": "file", "config_version": 1}
    mqtt_v1 = {"config_source": "mqtt", "config_version": 1}
    mqtt_v2 = {"config_source": "mqtt", "config_version": 2}
    for camera_id in ids:
        response = await api.get(url(camera_id))
        assert response.status_code == 200 and response.json()["config_version"] is None
        assert response.json()["applied"] is None

    # 첫 보고 전과 종료 후에는 null, 설정 없이 실행 중일 때만 명시적인 none이다.
    async with running_camera(front, None) as (empty, _):
        await check_applied(empty, None, {"config_source": "none", "config_version": None})
    offline = await retained(f"test/{front}/status")
    assert offline["state"] == "offline"
    assert await ingestor.handle(f"cctv/{front}/status", json.dumps(offline).encode()) == "status_saved"
    assert (await api.get(url(front))).json()["applied"] is None

    async with running_camera(night, night_path) as second:
        async with running_camera(front, path) as first:
            pipe, _ = first
            front_starts = await check_demo(first, "file", 4, t0)
            night_starts = await check_demo(second, "file", 1, t0, night=True)
            await check_applied(pipe, None, file_v4)
            await check_applied(second[0], None, file_v1)
            body = save_body(path)
            await save(front, body, file_v4)
            await check_transition(first, front_starts, "mqtt", 1)
            await check_applied(pipe, 1, mqtt_v1)
            assert second[0].config_source == "file" and len(second[1]) == 1
            await save(night, save_body(night_path), file_v1)
            await check_transition(second, night_starts, "mqtt", 1)
            await check_applied(second[0], 1, mqtt_v1)
            front_starts = await check_demo(first, "mqtt", 1, t0 + 40000)
            await check_demo(second, "mqtt", 1, t0 + 40000, night=True)
            v1 = await retained(topic)
            assert v1["rois"] == body["rois"] and v1["common"] == dict(body["common"], min_conf=0.10)

            # 같은 테스트 Client ID로 기존 연결만 끊는다. 브로커와 다른 카메라는 계속 동작한다.
            async with mqtt_client(pipe.publisher.client_id):
                await wait_for(lambda: not pipe.publisher.connected)
            assert pipe.config_version == 1 and pipe.rule_engine.active_count() == 3
            body["config_version"] = 1
            door = next(roi for roi in body["rois"] if roi["roi_id"] == "roi-door")
            door["polygon"] = [[0, 0], [0.1, 0], [0.1, 1], [0, 1]]
            await save(front, body, mqtt_v1)
            await check_transition(first, front_starts, "mqtt", 2)
            assert pipe.publisher.connected
            await check_applied(pipe, 2, mqtt_v2)
            await check_demo(first, "mqtt", 2, t0 + 80000, moved=True)
            v2 = await retained(topic)
            assert v2["config_version"] == 2 and v2["rois"] == body["rois"]

            # 잘못된 버전은 뒤의 오류 확인까지 기다려 앞 두 메시지도 처리됐음을 보장한다.
            for message in (dict(v1, config_version=2), v1, dict(v2, config_version=True)):
                await client.publish(topic, json.dumps(message).encode(), qos=1, retain=False)
            await wait_for(lambda: pipe.roi_error is not None)
            assert "config_version" in pipe.roi_error and pipe.config_version == 2
            assert pipe.rule_engine.active_count() == 2
            await check_applied(pipe, 2, mqtt_v2)

        # 새 엔진은 별도 재발행 없이 retained v2를 받아야 한다.
        async with running_camera(front, path) as restarted:
            pipe, _ = restarted
            await wait_for(lambda: pipe.config_source == "mqtt" and pipe.config_version == 2)
            await check_applied(pipe, 2, mqtt_v2)
            front_starts = await check_demo(restarted, "mqtt", 2, t0, moved=True)
            await client.publish(topic, b"", qos=1, retain=True)
            await check_transition(restarted, front_starts, "file", 4)
            await check_applied(pipe, 2, file_v4)
            await check_demo(restarted, "file", 4, t0 + 40000)
            assert await retained(topic) is None
            assert second[0].publisher.connected and second[0].config_version == 1 and len(second[1]) == 3

            # R-02는 이탈 조합을 저장할 수 있어도 수신 엔진은 잘못된 혼합 설정을 적용하지 않는다.
            leaving = {"type": "leaving", "requires": "intrusion", "lookback_ms": 600000}
            intrusion = door["rules"][0]
            loitering = body["rois"][0]["rules"][0]
            body["config_version"] = 2
            for rules, error in [([leaving], "동일 ROI"), ([loitering, leaving], "동일 ROI"),
                                 ([intrusion, leaving], "미지원"), ([intrusion, loitering], None)]:
                door["roi_id"] = f"roi-door-{body['config_version'] + 1}"
                door["rules"] = rules
                body["config_version"] = await save(front, body, file_v4)
                if error:
                    await wait_for(lambda: door["roi_id"] in (pipe.roi_error or ""))
                    assert error in pipe.roi_error
                    assert pipe.config_source == "file" and pipe.rule_engine.active_count() == 3
                    await check_applied(pipe, body["config_version"], file_v4)
                else:
                    await wait_for(lambda: pipe.config_version == body["config_version"])
                    assert pipe.config_source == "mqtt" and pipe.roi_error is None
                    await check_applied(pipe, body["config_version"], {
                        "config_source": "mqtt", "config_version": body["config_version"],
                    })


def test_demo_roi_mqtt(monkeypatch, tmp_path):
    # 두 파트 모두 app을 사용한다. 이 테스트 안에서만 엔진 패키지 경로에 백엔드를 추가한다.
    backend = ROOT / "backend"
    monkeypatch.setattr(app, "__path__", [*app.__path__, str(backend / "app")])
    monkeypatch.syspath_prepend(str(backend))
    from sqlalchemy import null
    from sqlalchemy.engine import make_url

    from app.config import RoiSettings
    from app.ingest.service import Ingestor
    from app.main import app as api_app
    from app.mqtt import publisher
    from app.roi_defaults import default_roi_config
    from tests.test_roi_mqtt import mqtt_client, retained
    from tests.test_rois_db import temporary_cameras, url

    db = make_url(os.environ["DATABASE_URL"])
    local = ("localhost", "127.0.0.1")
    if (HOST not in local or db.host not in local or db.database != "app" or db.port not in (None, 5432)
            or db.drivername != "postgresql+asyncpg" or "host" in db.query or "port" in db.query):
        pytest.fail("로컬 PostgreSQL 5432 app DB와 Mosquitto 1883만 허용합니다.")

    async def run():
        seed = default_roi_config()
        async with temporary_cameras(monkeypatch, seed, seed, engine_status=null()) as (api, engine, ids):
            if not all(re.fullmatch(r"t-[0-9a-f]{12}", key) for key in ids):
                pytest.fail("임시 카메라 ID만 허용합니다.")
            topics = {f"cctv/{key}/config/roi" for key in ids}
            cleanup = topics | {f"test/{key}/status" for key in ids}
            print("ROI 수신 테스트 임시 카메라:", *ids, flush=True)
            for target in cleanup:
                if await retained(target) is not None:
                    pytest.fail(f"기존 retained 메시지가 있어 중단합니다: {target}")

            def isolated_topic(camera_id, kind):
                if camera_id not in ids:
                    raise AssertionError("테스트 카메라가 아닙니다.")
                # LWT와 정상 종료 offline까지 기존 백엔드의 cctv/+/status 구독에서 격리한다.
                prefix = "cctv" if kind == "config/roi" else "test"
                return f"{prefix}/{camera_id}/{kind}"

            monkeypatch.setattr(mqtt_publisher, "topic", isolated_topic)
            # 백엔드 lifespan과 구독기는 시작하지 않고 R-02 알림을 받는 실제 발행기만 연결한다.
            monkeypatch.setattr(publisher, "list_saved_camera_ids", AsyncMock(return_value=[]))
            sender = publisher.RoiPublisher(engine, RoiSettings(0.10, {}))
            monkeypatch.setattr(api_app.state, "roi_publisher", sender)
            try:
                async with mqtt_client() as client, asyncio.TaskGroup() as tasks:
                    publish = client.publish

                    async def guarded_publish(target, data, *, qos, retain):
                        if target not in topics or qos != 1:
                            raise AssertionError("허용되지 않은 MQTT 발행")
                        await publish(target, data, qos=qos, retain=retain)

                    monkeypatch.setattr(client, "publish", guarded_publish)
                    task = tasks.create_task(sender.run(client))
                    await exercise(api, client, ids, tmp_path, mqtt_client, retained, url, Ingestor(engine))
                    task.cancel()
            finally:
                # 발행 작업과 엔진이 모두 종료된 뒤 독립 연결로 테스트 토픽만 정리한다.
                async with mqtt_client() as cleaner:
                    for target in cleanup:
                        await cleaner.publish(target, b"", qos=1, retain=True)
                for target in cleanup:
                    assert await retained(target) is None

    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(run())
