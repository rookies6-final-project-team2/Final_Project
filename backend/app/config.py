"""환경변수 설정. 값은 루트 .env에 두고 .env.example에는 이름만 적는다."""

import os
from dataclasses import dataclass


def database_url() -> str:
    """SQLAlchemy 접속 주소 (postgresql+asyncpg://...). 없으면 바로 실패한다."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL 환경변수가 없습니다. 루트 .env를 확인하세요.")
    return url


def _int_env(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    try:
        return int(value)
    except ValueError as e:
        raise RuntimeError(f"{name} 환경변수는 정수여야 합니다: {value!r}") from e


@dataclass(frozen=True)
class MqttSettings:
    """MQTT 구독 설정 (MQTT 메시지 규격서 v0.9 보완 2.1, 4.3).

    브로커 주소·계정·CA 경로는 코드에 고정하지 않고 .env에서 읽는다.
    MQTT_CA_PATH가 있으면 TLS로 접속하고 그 CA로 브로커 인증서를 검증한다(AWS 8883).
    """

    host: str
    port: int
    client_id: str
    username: str | None
    password: str | None
    ca_path: str | None

    @classmethod
    def from_env(cls) -> "MqttSettings":
        host = os.environ.get("MQTT_HOST")
        if not host:
            raise RuntimeError("MQTT_HOST 환경변수가 없습니다. 루트 .env를 확인하세요.")
        return cls(
            host=host,
            port=_int_env("MQTT_PORT", 1883),
            # 고정 값이어야 브로커가 꺼져 있던 동안의 events를 쌓아 둔다(규격서 2.1 backend-{번호})
            client_id=os.environ.get("MQTT_CLIENT_ID") or "backend-1",
            username=os.environ.get("MQTT_USERNAME") or None,
            password=os.environ.get("MQTT_PASSWORD") or None,
            ca_path=os.environ.get("MQTT_CA_PATH") or None,
        )


@dataclass(frozen=True)
class RetentionSettings:
    """detection_frames 보관 (DB 설계서 v0.7 보완 2.2: recv_ts 기준 5일(120시간), 주기 삭제. 12/17 6시간 → 5일, 오탐 후보 수집용)."""

    retention_hours: int
    interval_sec: int
    batch_limit: int

    @classmethod
    def from_env(cls) -> "RetentionSettings":
        return cls(
            retention_hours=_int_env("DETECTION_RETENTION_HOURS", 120),
            interval_sec=_int_env("DETECTION_CLEANUP_INTERVAL_SEC", 600),
            # 1회 삭제 행 수 상한. 넘는 행은 다음 주기에 지운다.
            batch_limit=_int_env("DETECTION_CLEANUP_BATCH_LIMIT", 100_000),
        )


def server_bind() -> tuple[str, int]:
    """uvicorn 바인딩 주소 (BACKEND_HOST, BACKEND_PORT).

    기본값은 이 PC에서만 접속하는 127.0.0.1:8000. 컨테이너에서는 Dockerfile이 BACKEND_HOST=0.0.0.0을 준다.
    포트 8000은 저장소 README 서비스·포트 표 기준.
    """
    host = os.environ.get("BACKEND_HOST") or "127.0.0.1"
    return host, _int_env("BACKEND_PORT", 8000)


def webrtc_base_url() -> str | None:
    """C-01 webrtc_url의 기준 주소 (WEBRTC_BASE_URL). 끝의 /는 뗀다. 없으면 None(webrtc_url null).

    webrtc_url = {WEBRTC_BASE_URL}/{stream_path}/whep (API 설계서 5장 예시 https://{host}/webrtc/cam2/whep).
    로컬 MediaMTX는 http://localhost:8889, AWS는 https://{host}/webrtc. 주소는 코드에 고정하지 않는다.
    """
    value = (os.environ.get("WEBRTC_BASE_URL") or "").strip().rstrip("/")
    return value or None


def live_detections_interval_ms() -> int:
    """S-02 전송 주기 (LIVE_DETECTIONS_INTERVAL_MS, 기본 200 = 초당 5회).

    API 설계서 4.1의 초기값이고 WBS 5.5·5.7 실측으로 바꾼다.
    """
    value = _int_env("LIVE_DETECTIONS_INTERVAL_MS", 200)
    if value <= 0:
        raise RuntimeError("LIVE_DETECTIONS_INTERVAL_MS는 1 이상이어야 합니다.")
    return value
