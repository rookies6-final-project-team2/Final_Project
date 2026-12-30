"""환경변수 설정. 값은 루트 .env에 두고 .env.example에는 이름만 적는다."""

import json
import math
import os
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit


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
class PlaybackSettings:
    """Playback 접속 정보와 카메라별 시각 보정값. 빈 값은 기본값으로 처리한다."""

    base_url: str
    timeout: float
    offsets: dict[str, int]
    auth: tuple[str, str] | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls) -> "PlaybackSettings":
        base = os.getenv("PLAYBACK_BASE_URL", "").strip().rstrip("/") or "http://127.0.0.1:9996"
        url = urlsplit(base)
        if url.scheme not in ("http", "https") or not url.hostname or url.username is not None:
            raise RuntimeError("PLAYBACK_BASE_URL에 계정 없는 HTTP(S) 주소를 지정하세요.")

        user = os.getenv("PLAYBACK_USERNAME", "")
        password = os.getenv("PLAYBACK_PASSWORD", "")
        if bool(user) != bool(password):
            raise RuntimeError("PLAYBACK_USERNAME과 PLAYBACK_PASSWORD는 함께 지정하세요.")

        try:
            timeout = float(os.getenv("PLAYBACK_TIMEOUT_SECONDS", "").strip() or "3")
            if not 0 < timeout < math.inf:
                raise ValueError
        except ValueError:
            raise RuntimeError("PLAYBACK_TIMEOUT_SECONDS는 양의 유한한 숫자여야 합니다.") from None

        try:
            offsets = json.loads(os.getenv("PLAYBACK_OFFSETS_MS", "").strip() or "{}")
        except ValueError:
            raise RuntimeError("PLAYBACK_OFFSETS_MS JSON 형식 오류") from None
        if not isinstance(offsets, dict) or any(
            not re.fullmatch(r"[a-z0-9-]+", key) or type(value) is not int for key, value in offsets.items()
        ):
            raise RuntimeError("PLAYBACK_OFFSETS_MS는 카메라별 정수 밀리초 JSON 객체여야 합니다.")
        return cls(base, timeout, offsets, (user, password) if user else None)

    def offset_ms(self, camera_id: str) -> int:
        """엔진 시각에 더할 값. 녹화 시점별 지연 변화는 반영하지 않는다."""
        return self.offsets.get(camera_id, 0)


@dataclass(frozen=True)
class RoiSettings:
    """이벤트 판정용 common.min_conf 설정. 엔진의 탐지 임계값과 별도로 관리한다."""

    min_conf: float
    min_conf_overrides: dict[str, float]

    @classmethod
    def from_env(cls) -> "RoiSettings":
        """공통값과 사용하지 않는 카메라를 포함한 모든 예외값을 검증한다."""
        # 이벤트 판정 정의서 D-6: 수집 기간에는 전 카메라에서 0.10을 유지한다.
        try:
            min_conf = float(os.environ.get("ROI_MIN_CONF", "").strip() or "0.10")
        except ValueError as e:
            raise RuntimeError("ROI_MIN_CONF는 숫자여야 합니다.") from e
        if not 0 <= min_conf <= 1:
            raise RuntimeError("ROI_MIN_CONF는 0~1 범위여야 합니다.")

        try:
            overrides = json.loads(os.environ.get("ROI_MIN_CONF_OVERRIDES", "").strip() or "{}")
        except json.JSONDecodeError as e:
            raise RuntimeError(f"ROI_MIN_CONF_OVERRIDES JSON 형식 오류: {e}") from e
        if not isinstance(overrides, dict):
            raise RuntimeError("ROI_MIN_CONF_OVERRIDES는 카메라별 값을 담은 JSON 객체여야 합니다.")

        for camera_id, value in overrides.items():
            if not re.fullmatch(r"[a-z0-9-]+", camera_id):
                raise RuntimeError(f"ROI_MIN_CONF_OVERRIDES 카메라 ID 형식 오류: {camera_id!r}")
            if type(value) not in (int, float) or not 0 <= value <= 1:
                raise RuntimeError(f"ROI_MIN_CONF_OVERRIDES[{camera_id}]는 0~1 범위의 숫자여야 합니다.")
            overrides[camera_id] = float(value)
        return cls(min_conf=min_conf, min_conf_overrides=overrides)

    def min_conf_for(self, camera_id: str) -> float:
        """카메라별 판정 최소 신뢰도를 반환하고, 지정되지 않은 카메라는 공통값을 쓴다."""
        return self.min_conf_overrides.get(camera_id, self.min_conf)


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


@dataclass(frozen=True)
class SessionSettings:
    idle_timeout_ms: int
    absolute_timeout_ms: int
    cookie_name: str
    cookie_secure: bool
    cookie_samesite: str

    @classmethod
    def from_env(cls) -> "SessionSettings":
        idle_timeout_ms = _int_env("SESSION_IDLE_TIMEOUT_MS", 1_800_000)
        absolute_timeout_ms = _int_env("SESSION_ABSOLUTE_TIMEOUT_MS", 28_800_000)
        cookie_name = os.environ.get("SESSION_COOKIE_NAME", "session_id").strip()
        cookie_secure_raw = (
            os.environ.get("SESSION_COOKIE_SECURE", "false").strip().lower()
        )
        cookie_samesite = (
            os.environ.get("SESSION_COOKIE_SAMESITE", "").strip().lower() or "lax"
        )

        if idle_timeout_ms <= 0:
            raise RuntimeError("SESSION_IDLE_TIMEOUT_MS는 0보다 커야합니다.")
        if absolute_timeout_ms < idle_timeout_ms:
            raise RuntimeError(
                "SESSION_ABSOLUTE_TIMEOUT_MS는 유휴 만료 시간 이상이어야 합니다."
            )
        if cookie_name == "":
            raise RuntimeError("SESSION_COOKIE_NAME은 빈 문자열일 수 없습니다.")
        if cookie_secure_raw not in ("true", "false"):
            raise RuntimeError("SESSION_COOKIE_SECURE은 TRUE OR FALSE여야 합니다.")
        cookie_secure = cookie_secure_raw == "true"
        if cookie_samesite not in ("strict", "lax", "none"):
            raise RuntimeError(
                "SESSION_COOKIE_SAMESITE는 STRICT, LAX, NONE 세 개의 값 중 하나여야 합니다."
            )
        if cookie_samesite == "none" and not cookie_secure:
            raise RuntimeError(
                "SESSION_COOKIE_SAMESITE의 값이 NONE일때 SESSION_COOKIE_SECURE값은 TRUE여야 합니다."
            )

        return cls(
            idle_timeout_ms=idle_timeout_ms,
            absolute_timeout_ms=absolute_timeout_ms,
            cookie_name=cookie_name,
            cookie_secure=cookie_secure,
            cookie_samesite=cookie_samesite,
        )
