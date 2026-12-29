"""mqtt_publisher.py 단위 테스트. 가짜 클라이언트로 끊김 · 큐 · LWT · ROI 구독을 확인한다.

실행: engine/ 폴더에서 `python -m pytest tests/test_mqtt_publisher.py -q`
실제 브로커 확인은 engine/README.md 의 로컬 mosquitto 절차(3.6 6번)로 한다.
"""
import json
from types import SimpleNamespace

import pytest

from app.mqtt_publisher import MqttPublisher, MqttSettings

MQTT_ERR_NO_CONN = 4  # paho.mqtt.client.MQTT_ERR_NO_CONN
MQTT_ERR_QUEUE_SIZE = 15  # paho.mqtt.client.MQTT_ERR_QUEUE_SIZE


class FakeInfo:
    def __init__(self, rc):
        self.rc = rc
        self.waited = False

    def wait_for_publish(self, timeout=None):
        self.waited = True


class FakeClient:
    """paho Client 에서 발행기가 쓰는 메서드만 흉내 낸다. connect()/drop() 으로 브로커 접속 · 끊김을 만든다."""

    def __init__(self, client_id):
        self.client_id = client_id
        self.published = []  # (topic, payload dict, qos, retain)
        self.will = None
        self.auth = None
        self.tls = None
        self.started = False
        self.disconnected = False
        self.fail_publish = False  # 끊긴 걸 아직 모르는 순간: paho 는 QoS 1 이상을 내부 큐에 넣고 NO_CONN 을 돌려줌
        self.queue_full = False  # paho 내부 큐가 가득 참: 넣지 않고 QUEUE_SIZE
        self.paho_pending = []  # NO_CONN 으로 paho 내부 큐에 남은 메시지 (재접속 때 on_connect 다음에 다시 보냄)
        self.on_connect = None
        self.on_disconnect = None
        self.on_message = None
        self.on_subscribe = None
        self.subscriptions = []
        self.subscribe_rc = 0

    def username_pw_set(self, username, password):
        self.auth = (username, password)

    def tls_set(self, ca_certs, cert_reqs):
        self.tls = ca_certs

    def will_set(self, topic, payload, qos, retain):
        assert not self.started, "LWT 는 접속 전에 등록해야 함"
        self.will = (topic, json.loads(payload), qos, retain)

    def reconnect_delay_set(self, min_delay, max_delay):
        self.delay = (min_delay, max_delay)

    def max_queued_messages_set(self, n):
        self.max_queued = n

    def connect_async(self, host, port, keepalive):
        self.addr = (host, port)

    def loop_start(self):
        self.started = True

    def loop_stop(self):
        self.started = False

    def disconnect(self):
        self.disconnected = True

    def subscribe(self, topic, qos=0):
        self.subscriptions.append((topic, qos))
        return self.subscribe_rc, len(self.subscriptions)

    def publish(self, topic, payload, qos=0, retain=False):
        if self.queue_full:
            return FakeInfo(MQTT_ERR_QUEUE_SIZE)
        if self.fail_publish:
            if qos > 0:
                self.paho_pending.append((topic, json.loads(payload), qos, retain))
            return FakeInfo(MQTT_ERR_NO_CONN)
        self.published.append((topic, json.loads(payload), qos, retain))
        info = FakeInfo(0)
        self.last_info = info
        return info

    # 테스트용: 브로커 쪽 사건
    def connect(self, rc=0):
        self.on_connect(self, None, {}, rc)
        if rc == 0:  # paho _handle_connack: on_connect 다음에 내부 큐의 메시지를 다시 보냄
            self.published.extend(self.paho_pending)
            self.paho_pending = []

    def drop(self):
        self.on_disconnect(self, None, 1)

    def receive(self, topic, payload, retain=False):
        self.on_message(self, None, SimpleNamespace(topic=topic, payload=payload, retain=retain))

    def topics(self):
        return [p[0] for p in self.published]


def make(settings=None, queue_max=1000, on_roi_config=None):
    clients = []

    def factory(client_id):
        c = FakeClient(client_id)
        clients.append(c)
        return c

    pub = MqttPublisher("cam1", settings or MqttSettings(), client_factory=factory, queue_max=queue_max)
    pub.start(on_roi_config=on_roi_config)
    return pub, (clients[0] if clients else None)


def ev(seq):
    return {"event_id": "e1", "seq": seq, "camera_id": "cam1", "state": "update"}


def test_client_id_and_lwt_registered_before_connect():
    pub, c = make()
    assert c.client_id == "engine-cam1"
    topic, payload, qos, retain = c.will
    assert topic == "cctv/cam1/status"
    assert payload["state"] == "offline" and payload["ts"] is None
    assert (qos, retain) == (1, True)
    assert c.delay == (3, 3)
    assert c.addr == ("mosquitto", 1883)


def test_auth_and_tls_from_settings():
    s = MqttSettings(host="10.8.0.1", port=8883, ca_path="/certs/ca.crt", username="engine-cam1", password="pw")
    _, c = make(s)
    assert c.auth == ("engine-cam1", "pw")
    assert c.tls == "/certs/ca.crt"
    assert c.addr == ("10.8.0.1", 8883)


def test_local_is_anonymous_without_tls():
    _, c = make()
    assert c.auth is None
    assert c.tls is None


def test_settings_from_env_per_camera(monkeypatch):
    monkeypatch.setenv("MQTT_HOST", "10.8.0.1")
    monkeypatch.setenv("MQTT_PORT", "8883")
    monkeypatch.setenv("MQTT_CA_PATH", "/certs/ca.crt")
    monkeypatch.setenv("MQTT_USERNAME_CAM2", "engine-cam2")
    monkeypatch.setenv("MQTT_PASSWORD_CAM2", "pw2")
    monkeypatch.setenv("MQTT_USERNAME_CAM1", "engine-cam1")
    s = MqttSettings.from_env("cam2")
    assert (s.host, s.port, s.ca_path, s.username, s.password) == ("10.8.0.1", 8883, "/certs/ca.crt", "engine-cam2", "pw2")
    assert s.enabled is True


def test_settings_defaults_when_env_empty(monkeypatch):
    for name in ("MQTT_ENABLED", "MQTT_HOST", "MQTT_PORT", "MQTT_CA_PATH", "MQTT_USERNAME_CAM1", "EVENT_LOG_PATH"):
        monkeypatch.setenv(name, "")  # compose 가 빈 값으로 넘기는 경우
    s = MqttSettings.from_env("cam1")
    assert s == MqttSettings()


def test_detections_dropped_while_disconnected():
    pub, c = make()
    assert pub.publish_detections({"frame_seq": 1}) is False
    assert pub.dropped_detections == 1
    c.connect()
    assert pub.publish_detections({"frame_seq": 2}) is True
    assert c.published == [("cctv/cam1/detections", {"frame_seq": 2}, 0, False)]


def test_events_queued_while_disconnected_then_sent_in_order():
    pub, c = make()
    for i in range(3):
        pub.publish_event(ev(i))
    assert c.published == []
    assert pub.queued_events == 3
    c.connect()
    assert [p[1]["seq"] for p in c.published] == [0, 1, 2]
    assert all(p[0] == "cctv/cam1/events" and p[2] == 1 and p[3] is False for p in c.published)
    assert pub.queued_events == 0


def test_event_queue_drops_oldest_when_full():
    pub, c = make(queue_max=1000)
    for i in range(1001):
        pub.publish_event(ev(i))
    assert pub.queued_events == 1000
    assert pub.dropped_events == 1
    c.connect()
    seqs = [p[1]["seq"] for p in c.published]
    assert seqs[0] == 1 and seqs[-1] == 1000 and len(seqs) == 1000


def test_events_sent_immediately_when_connected_and_requeued_after_drop():
    pub, c = make()
    c.connect()
    pub.publish_event(ev(0))
    c.drop()
    pub.publish_event(ev(1))
    pub.publish_event(ev(2))
    assert [p[1]["seq"] for p in c.published] == [0]
    c.connect()
    assert [p[1]["seq"] for p in c.published] == [0, 1, 2]


@pytest.mark.parametrize("on_roi_config", [None, lambda payload: None], ids=["publish_only", "with_roi"])
def test_no_conn_publish_is_not_sent_twice(on_roi_config):
    """NO_CONN 이면 paho 가 이미 큐에 넣었으므로 우리 큐에서 빼야 재접속 후 한 번만 나간다(중복 발행 수정)."""
    pub, c = make(on_roi_config=on_roi_config)
    c.connect()
    c.fail_publish = True  # 끊긴 걸 아직 모르는 순간
    pub.publish_event(ev(0))
    assert pub.queued_events == 0
    c.fail_publish = False
    c.drop()
    pub.publish_event(ev(1))  # 끊긴 동안: 우리 큐에만
    c.connect()
    assert sorted(p[1]["seq"] for p in c.published) == [0, 1]


def test_queue_size_failure_keeps_event_in_queue():
    """paho 내부 큐가 가득 차 받지 않은 메시지는 우리 큐에 남겨 두고 재접속 때 한 번 보낸다."""
    pub, c = make()
    c.connect()
    c.queue_full = True
    pub.publish_event(ev(0))
    assert pub.queued_events == 1
    c.queue_full = False
    c.drop()
    c.connect()
    assert [p[1]["seq"] for p in c.published] == [0]
    assert pub.queued_events == 0


def test_status_latest_only_sent_on_reconnect():
    pub, c = make()
    pub.publish_status({"state": "online", "ts": 1})
    pub.publish_status({"state": "online", "ts": 2})
    c.connect()
    status = [p for p in c.published if p[0] == "cctv/cam1/status"]
    assert status == [("cctv/cam1/status", {"state": "online", "ts": 2}, 1, True)]


def test_connect_refused_keeps_queue():
    pub, c = make()
    pub.publish_event(ev(0))
    c.connect(rc=5)  # 인증 실패
    assert pub.connected is False
    assert pub.queued_events == 1


def test_close_publishes_offline_last_then_disconnects():
    pub, c = make()
    c.connect()
    pub.publish_event(ev(0) | {"state": "end"})
    pub.close()
    last_topic, last_payload, qos, retain = c.published[-1]
    assert last_topic == "cctv/cam1/status" and last_payload["state"] == "offline"
    assert (qos, retain) == (1, True)
    assert c.last_info.waited
    assert c.disconnected and not c.started


def test_close_while_disconnected_does_not_wait():
    pub, c = make()
    pub.close()
    assert c.published == []
    assert c.disconnected


def test_disabled_publishes_nothing_but_logs_events(tmp_path):
    log_path = tmp_path / "events.jsonl"
    pub, c = make(MqttSettings(enabled=False, event_log_path=str(log_path)))
    assert c is None  # 클라이언트를 만들지 않음
    pub.publish_detections({"frame_seq": 1})
    pub.publish_event(ev(0))
    pub.publish_status({"state": "online"})
    pub.close()
    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["seq"] for line in lines] == [0]


def test_event_log_also_written_when_enabled(tmp_path):
    log_path = tmp_path / "events.jsonl"
    pub, c = make(MqttSettings(event_log_path=str(log_path)))
    c.connect()
    pub.publish_event(ev(0))
    pub.publish_event(ev(1))
    assert len(log_path.read_text(encoding="utf-8").splitlines()) == 2
    assert len(c.published) == 2


@pytest.mark.parametrize("camera_id", ["cam1", "cam2"])
def test_one_connection_per_camera(camera_id):
    clients = []
    pub = MqttPublisher(camera_id, MqttSettings(), client_factory=lambda cid: clients.append(FakeClient(cid)) or clients[-1])
    pub.start()
    assert clients[0].client_id == f"engine-{camera_id}"
    assert clients[0].will[0] == f"cctv/{camera_id}/status"
    assert clients[0].will[1]["camera_id"] == camera_id


def test_connect_fail_is_counted_and_reset_on_connect(capsys):
    pub, c = make()
    c.on_connect_fail(c, None)  # TLS 인증서 검증 실패 등
    c.on_connect_fail(c, None)
    assert pub.connect_failures == 2
    assert "접속 실패" in capsys.readouterr().out
    c.connect()
    assert pub.connect_failures == 0


def test_publish_only_does_not_subscribe():
    _, c = make()
    c.connect()
    c.drop()
    c.connect()
    assert c.subscriptions == []
    assert c.on_message is None and c.on_subscribe is None


@pytest.mark.parametrize("camera_id", ["cam1", "cam2"])
def test_roi_subscribes_only_on_success_and_resubscribes(camera_id, capsys):
    received = []
    c = FakeClient(f"engine-{camera_id}")
    pub = MqttPublisher(camera_id, MqttSettings(), client_factory=lambda cid: c)
    pub.start(on_roi_config=received.append)
    c.connect(rc=5)
    assert c.subscriptions == []
    topic = f"cctv/{camera_id}/config/roi"
    c.connect()
    assert c.subscriptions == [(topic, 1)]
    c.on_subscribe(c, None, 1, (1,))
    c.receive(topic, b'{"config_version":1}', retain=True)
    c.drop()
    c.connect()
    assert c.subscriptions == [(topic, 1), (topic, 1)]
    c.on_subscribe(c, None, 2, [1])
    c.receive(topic, b'{"config_version":2}', retain=True)
    assert received == [b'{"config_version":1}', b'{"config_version":2}']
    assert "[warn] ROI 구독" not in capsys.readouterr().out


def test_roi_forwards_only_exact_topic_including_live_delete():
    received = []
    _, c = make(on_roi_config=received.append)
    c.connect()
    c.receive("cctv/cam2/config/roi", b"other")
    c.receive("cctv/cam1/config/roi/extra", b"extra")
    c.receive("cctv/cam1/events", b"event")
    c.receive("cctv/cam1/config/roi", b"\xff")  # 형식 검증은 판정 작업 스레드가 맡는다.
    c.receive("cctv/cam1/config/roi", b"", retain=False)
    c.receive("cctv/cam1/config/roi", b"", retain=True)
    assert received == [b"\xff", b"", b""]


@pytest.mark.parametrize("failure", ["rc", "exception", "denied", "downgraded"])
def test_roi_subscription_failure_keeps_publishing_and_retries_on_reconnect(failure, capsys, monkeypatch):
    pub, c = make(on_roi_config=lambda payload: None)
    pub.publish_event(ev(0))
    with monkeypatch.context() as patch:
        if failure == "rc":
            patch.setattr(c, "subscribe_rc", MQTT_ERR_NO_CONN)
        elif failure == "exception":
            def fail(topic, qos):
                raise RuntimeError("subscribe failed")
            patch.setattr(c, "subscribe", fail)
        c.connect()
        if failure in ("denied", "downgraded"):
            c.on_subscribe(c, None, 1, (128,) if failure == "denied" else (0,))
    assert "[warn] ROI 구독" in capsys.readouterr().out
    assert pub.connected and pub.queued_events == 0
    pub.publish_event(ev(1))
    assert [p[1] for p in c.published] == [ev(0), ev(1)]
    attempts = len(c.subscriptions)
    c.drop()
    c.connect()
    assert c.subscriptions[attempts:] == [("cctv/cam1/config/roi", 1)]


def test_roi_callback_error_does_not_interrupt_next_delivery_or_publish(capsys):
    received = []

    def receive(payload):
        if not payload:
            raise ValueError("test")
        received.append(payload)

    pub, c = make(on_roi_config=receive)
    c.connect()
    c.receive("cctv/cam1/config/roi", b"")
    assert "[warn] ROI 수신" in capsys.readouterr().out
    c.receive("cctv/cam1/config/roi", b"next")
    assert received == [b"next"]
    assert pub.publish_detections({"frame_seq": 1})
    assert c.published == [("cctv/cam1/detections", {"frame_seq": 1}, 0, False)]


def test_roi_shares_authenticated_connection_and_preserves_replay_and_offline():
    settings = MqttSettings(port=8883, ca_path="/certs/ca.crt", username="engine-cam1", password="pw")
    pub, c = make(settings, on_roi_config=lambda payload: None)
    assert c.client_id == "engine-cam1" and c.auth == ("engine-cam1", "pw")
    assert c.tls == settings.ca_path
    assert c.will[0] == "cctv/cam1/status" and c.will[1]["state"] == "offline"
    assert c.will[2:] == (1, True)
    c.connect()
    c.drop()
    pub.publish_event(ev(1))
    pub.publish_event(ev(2))
    pub.publish_status({"ts": 1})
    pub.publish_status({"ts": 2})
    assert not pub.publish_detections({"frame_seq": 1})
    c.connect()
    assert pub.publish_detections({"frame_seq": 2})
    assert c.published == [
        ("cctv/cam1/events", ev(1), 1, False),
        ("cctv/cam1/events", ev(2), 1, False),
        ("cctv/cam1/status", {"ts": 2}, 1, True),
        ("cctv/cam1/detections", {"frame_seq": 2}, 0, False),
    ]
    pub.close()
    assert c.published[-1] == c.will
    assert c.disconnected and not c.started
