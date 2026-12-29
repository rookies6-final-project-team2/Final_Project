"""
MQTT 발행기 (WBS 3.6) · ROI 설정 구독 — 카메라 1대당 MQTT 연결 1개

기준: MQTT 메시지 규격서 v0.9 보완 2.1(클라이언트 ID · 인증) · 2.2(QoS · retain) · 3.3(LWT) · 4.1(끊김) · 4.2(종료)
- 클라이언트 ID engine-{camera_id}. 한 프로세스에서 cam1 · cam2를 처리해도 카메라마다 이 객체를 하나씩 만든다
  (LWT는 연결 하나에 하나라서, 카메라별 offline을 알리려면 연결도 카메라별이어야 함)
- 접속 전에 LWT(status offline, QoS 1, retain)를 등록한다. 비정상 종료 시 브로커가 대신 발행한다
- 재접속은 paho 네트워크 스레드가 3초 간격으로 한다. publish_* 는 막히지 않아 프레임 스레드에서 바로 불러도 된다
- ROI 수신 콜백이 있으면 접속할 때마다 자기 카메라의 config/roi만 QoS 1로 구독한다(규격서 3.4)
- 끊긴 동안: detections 버림 / events 메모리 큐(최대 1000건, 넘치면 오래된 것부터 버림) → 다시 붙으면 순서대로 /
  status 최신 1건만 보관 → 다시 붙으면 발행
- MQTT_ENABLED=false 면 발행하지 않는다. EVENT_LOG_PATH 가 있으면 events 를 JSON Lines 로 기록한다(켜져 있어도 함께 기록)

환경변수 (compose.yaml gst-engine 이 .env 의 ENGINE_MQTT_* 를 이 이름으로 넘김)
  MQTT_ENABLED                 기본 true
  MQTT_HOST / MQTT_PORT        기본 mosquitto / 1883
  MQTT_CA_PATH                 있으면 TLS, 이 CA 로 브로커 인증서 검증 (AWS 8883)
  MQTT_USERNAME_{CAMERA_ID}    예: MQTT_USERNAME_CAM1. 비어 있으면 익명 (로컬)
  MQTT_PASSWORD_{CAMERA_ID}
  EVENT_LOG_PATH               events 기록 파일 (선택)
"""
import json
import os
import ssl
import threading
from collections import deque
from dataclasses import dataclass

try:
    from app.mqtt_messages import offline_payload, to_payload, topic  # engine/ 에서 pytest · python -m app.xxx
except ModuleNotFoundError:
    from mqtt_messages import offline_payload, to_payload, topic  # 컨테이너: app/ 내용이 /app 에 바로 복사됨

# 재접속 간격(초). RTSP 재연결(RECONNECT_SEC)과 같은 값 (규격서 4.1)
RECONNECT_SEC = 3
# 끊긴 동안 보관할 events 최대 건수 (규격서 4.1). 실측 후 조정 (6.2 #4)
EVENT_QUEUE_MAX = 1000
# 정상 종료 때 offline 발행 확인을 기다리는 최대 시간(초)
CLOSE_TIMEOUT_SEC = 5.0

MQTT_ERR_SUCCESS = 0  # paho.mqtt.client.MQTT_ERR_SUCCESS 와 같은 값 (테스트에서 paho 없이 쓰려고 따로 둠)
MQTT_ERR_NO_CONN = 4  # paho.mqtt.client.MQTT_ERR_NO_CONN (1.6.1 · 2.x 같은 값)


def log(cam_id, msg):
    print(f"[{cam_id}][mqtt] {msg}", flush=True)


def _env_bool(name, default):
    value = os.getenv(name, "").strip().lower()
    if not value:
        return default
    return value in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class MqttSettings:
    enabled: bool = True
    host: str = "mosquitto"
    port: int = 1883
    ca_path: str | None = None
    username: str | None = None
    password: str | None = None
    event_log_path: str | None = None

    @classmethod
    def from_env(cls, camera_id):
        """카메라별 계정은 MQTT_USERNAME_CAM1 처럼 camera_id 를 대문자로 붙여 읽는다."""
        suffix = camera_id.upper().replace("-", "_")
        return cls(
            enabled=_env_bool("MQTT_ENABLED", True),
            host=os.getenv("MQTT_HOST", "").strip() or "mosquitto",
            port=int(os.getenv("MQTT_PORT", "").strip() or 1883),
            ca_path=os.getenv("MQTT_CA_PATH", "").strip() or None,
            username=os.getenv(f"MQTT_USERNAME_{suffix}", "").strip() or None,
            password=os.getenv(f"MQTT_PASSWORD_{suffix}") or None,
            event_log_path=os.getenv("EVENT_LOG_PATH", "").strip() or None,
        )


def _paho_client(client_id):
    """paho 클라이언트 생성. 1.6(Ubuntu 24.04 apt)과 2.x(pip 최신) 모두 VERSION1 콜백 형식으로 맞춘다."""
    import paho.mqtt.client as mqtt  # 테스트에서는 가짜 클라이언트를 쓰므로 여기서만 import

    kwargs = {"client_id": client_id, "clean_session": True, "protocol": mqtt.MQTTv311}
    if hasattr(mqtt, "CallbackAPIVersion"):  # paho 2.x
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, **kwargs)
    return mqtt.Client(**kwargs)


class MqttPublisher:
    """카메라 1대의 MQTT 발행. start() → publish_*() → close() 순서로 쓴다."""

    def __init__(self, camera_id, settings=None, client_factory=_paho_client, queue_max=EVENT_QUEUE_MAX):
        self.camera_id = camera_id
        self.client_id = f"engine-{camera_id}"
        self.settings = settings or MqttSettings.from_env(camera_id)
        self._client_factory = client_factory
        self._client = None
        self._lock = threading.Lock()  # 프레임 스레드와 paho 네트워크 스레드(on_connect)가 함께 씀
        self._connected = False
        self._events = deque(maxlen=queue_max)
        self._last_status = None
        self._roi_topic = topic(camera_id, "config/roi")
        self._on_roi_config = None
        self._log_lock = threading.Lock()
        # 상태 확인 · status.last_error 용 카운터
        self.dropped_events = 0
        self.dropped_detections = 0
        self.connect_failures = 0

    @property
    def connected(self):
        return self._connected

    @property
    def queued_events(self):
        return len(self._events)

    # ---------- 시작 · 종료 ----------
    def start(self, on_roi_config=None):
        """LWT 등록 후 백그라운드 접속 시작. 브로커가 없으면 3초마다 다시 시도한다.

        on_roi_config(payload)는 네트워크 스레드에서 호출되므로 원본 bytes를 작업 스레드에 전달만 한다.
        """
        if not self.settings.enabled:
            log(self.camera_id, "MQTT_ENABLED=false: 발행하지 않음")
            return
        s = self.settings
        client = self._client_factory(self.client_id)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_connect_fail = self._on_connect_fail  # TCP · TLS 단계 실패 (주소 · 터널 · CA 인증서 문제)
        self._on_roi_config = on_roi_config
        if on_roi_config is not None:
            client.on_subscribe = self._on_subscribe
            client.on_message = self._on_message
        if s.username:
            client.username_pw_set(s.username, s.password)
        if s.ca_path:
            client.tls_set(ca_certs=s.ca_path, cert_reqs=ssl.CERT_REQUIRED)
        # LWT 는 접속(CONNECT) 패킷에 실리므로 반드시 connect 전에 등록
        client.will_set(topic(self.camera_id, "status"), to_payload(offline_payload(self.camera_id)), qos=1, retain=True)
        client.reconnect_delay_set(min_delay=RECONNECT_SEC, max_delay=RECONNECT_SEC)
        # paho 내부 대기열도 같은 크기로 제한 (끊긴 순간 publish 한 QoS 1 메시지가 무한히 쌓이지 않게)
        client.max_queued_messages_set(self._events.maxlen)
        self._client = client
        log(self.camera_id, f"접속 시작 {s.host}:{s.port} client_id={self.client_id} tls={'on' if s.ca_path else 'off'}")
        client.connect_async(s.host, s.port, keepalive=30)
        client.loop_start()

    def close(self, timeout=CLOSE_TIMEOUT_SEC):
        """정상 종료 (규격서 4.2). 호출 전에 진행 중 이벤트를 engine_stop 으로 end 해서 publish_event 로 넘겨 둔다.

        offline 을 직접 발행하고 발행 확인을 기다린 뒤 끊는다. 정상 DISCONNECT 라 브로커는 LWT 를 보내지 않는다.
        """
        client = self._client
        if client is None:
            return
        with self._lock:
            left = len(self._events)
            if self._connected:
                info = client.publish(
                    topic(self.camera_id, "status"), to_payload(offline_payload(self.camera_id)), qos=1, retain=True
                )
            else:
                info = None
        if left:
            log(self.camera_id, f"[warn] 끊긴 상태로 종료: 보내지 못한 events {left}건")
        if info is not None:
            try:
                info.wait_for_publish(timeout)
            except (RuntimeError, ValueError) as e:
                log(self.camera_id, f"[warn] offline 발행 확인 실패: {e}")
        client.disconnect()
        client.loop_stop()
        self._client = None
        self._connected = False
        log(self.camera_id, "접속 종료")

    # ---------- 발행 (프레임 스레드에서 호출) ----------
    def publish_detections(self, message):
        """QoS 0. 끊겨 있으면 버린다."""
        if self._client is None or not self._connected:
            self.dropped_detections += 1
            return False
        info = self._client.publish(topic(self.camera_id, "detections"), to_payload(message), qos=0)
        return info.rc == MQTT_ERR_SUCCESS

    def publish_event(self, message):
        """QoS 1. 큐에 넣고, 붙어 있으면 바로 비운다. 끊겨 있으면 다시 붙을 때 순서대로 보낸다."""
        self._write_event_log(message)
        if not self.settings.enabled:
            return
        with self._lock:
            if len(self._events) == self._events.maxlen:
                self.dropped_events += 1  # deque(maxlen)가 가장 오래된 것을 자동으로 버림
                if self.dropped_events == 1 or self.dropped_events % 100 == 0:
                    log(self.camera_id, f"[warn] events 큐가 가득 차 오래된 것을 버림 (누적 {self.dropped_events}건)")
            self._events.append(message)
            if self._connected:
                self._flush_events()

    def publish_status(self, message):
        """QoS 1, retain. 최신 1건을 기억해 두었다가 다시 붙으면 그것을 발행한다."""
        if not self.settings.enabled:
            return
        with self._lock:
            self._last_status = message
            if self._connected:
                self._client.publish(topic(self.camera_id, "status"), to_payload(message), qos=1, retain=True)

    # ---------- 내부 ----------
    def _flush_events(self):
        """self._lock 을 잡은 상태에서 호출. 앞에서부터 보내고, paho 가 받지 않은 것만 남겨 두고 멈춘다.

        NO_CONN(끊긴 걸 아직 모르는 순간)은 보낸 것으로 본다. paho 는 QoS 1 메시지를 먼저 내부 큐(_out_messages)에
        넣고 나서 소켓이 없으면 NO_CONN 을 돌려주며, 재접속 때(on_connect 다음) 그 메시지를 스스로 다시 보낸다
        (paho-mqtt 1.6.1 · 2.1 Client.publish). 여기서 다시 보내면 같은 (event_id, seq)가 두 번 나간다.
        QUEUE_SIZE 등 그 밖의 실패는 paho 가 큐에 넣지 않은 것이라 남겨 두고 재접속 때 보낸다.
        """
        while self._events:
            info = self._client.publish(topic(self.camera_id, "events"), to_payload(self._events[0]), qos=1)
            if info.rc not in (MQTT_ERR_SUCCESS, MQTT_ERR_NO_CONN):
                break
            self._events.popleft()

    def _on_connect(self, client, _userdata, _flags, rc):
        """paho 네트워크 스레드. rc 0 = 접속 성공."""
        if rc != 0:
            log(self.camera_id, f"[warn] 접속 거부 rc={rc} (계정 · ACL · 인증서 확인)")
            return
        self.connect_failures = 0
        with self._lock:
            self._connected = True
            pending = len(self._events)
            self._flush_events()
            if self._last_status is not None:
                client.publish(topic(self.camera_id, "status"), to_payload(self._last_status), qos=1, retain=True)
        log(self.camera_id, f"접속됨, 쌓인 events {pending}건 발행")
        if self._on_roi_config is not None:
            # clean_session=True라 재접속 때도 구독해야 한다. 발행 잠금 밖에서 요청한다.
            try:
                rc, _ = client.subscribe(self._roi_topic, qos=1)
            except Exception as exc:
                log(self.camera_id, f"[warn] ROI 구독 요청 실패: {exc}")
                return
            if rc != MQTT_ERR_SUCCESS:
                log(self.camera_id, f"[warn] ROI 구독 요청 실패 rc={rc}")

    def _on_subscribe(self, _client, _userdata, _mid, granted_qos):
        """MQTT 3.1.1 SUBACK. 구독은 ROI 한 건이며 요청 성공과 브로커 승인은 별개다."""
        if not granted_qos or granted_qos[0] == 128:
            log(self.camera_id, f"[warn] ROI 구독 거부: {self._roi_topic} (ACL 확인)")
        elif granted_qos[0] != 1:
            log(self.camera_id, f"[warn] ROI 구독 QoS 불일치: 요청 1, 승인 {granted_qos[0]}")

    def _on_message(self, _client, _userdata, message):
        if message.topic != self._roi_topic:
            return
        try:
            # 실시간 설정 삭제는 retain=False로도 오므로 빈 payload까지 그대로 전달한다.
            self._on_roi_config(message.payload)
        except Exception as exc:  # 수신 처리 오류로 발행과 재접속까지 멈추지 않게 한다.
            log(self.camera_id, f"[warn] ROI 수신 콜백 실패: {exc}")

    def _on_connect_fail(self, _client, _userdata):
        """paho 네트워크 스레드. 브로커까지 TCP · TLS 연결이 안 됨. 3초 뒤 다시 시도한다. 로그는 처음과 10회마다."""
        self.connect_failures += 1
        if self.connect_failures == 1 or self.connect_failures % 10 == 0:
            s = self.settings
            log(
                self.camera_id,
                f"[warn] 접속 실패 {s.host}:{s.port} (누적 {self.connect_failures}회). "
                f"브로커 주소 · 터널 · CA 인증서 확인, {RECONNECT_SEC}초 뒤 재시도",
            )

    def _on_disconnect(self, _client, _userdata, rc):
        """rc 0 = 우리가 끊음(close), 그 외 = 끊김 → paho 가 3초 뒤 다시 접속."""
        with self._lock:
            self._connected = False
        if rc != 0:
            log(self.camera_id, f"[warn] 접속 끊김 rc={rc}, {RECONNECT_SEC}초 뒤 재접속")

    def _write_event_log(self, message):
        path = self.settings.event_log_path
        if not path:
            return
        line = json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n"
        with self._log_lock, open(path, "a", encoding="utf-8") as f:
            f.write(line)
