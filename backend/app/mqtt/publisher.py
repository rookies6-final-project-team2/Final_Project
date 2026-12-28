"""저장된 카메라별 ROI 전체 설정을 브로커에 발행한다(MQTT 규격서 3.4)."""

import asyncio
import json
import logging

import aiomqtt
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import AsyncEngine

from app.api.roi_schemas import RoiSaveRequest
from app.config import RoiSettings
from app.ingest.service import is_connection_error
from app.query.cameras import get_saved_roi_config, list_saved_camera_ids

log = logging.getLogger(__name__)

PUBLISH_TIMEOUT = 5.0  # PUBACK 대기로 다른 카메라의 발행이 계속 밀리지 않도록 제한
RETRY_INTERVAL = 3.0  # 구독 재접속과 같은 간격


def build_roi_message(camera_id: str, config: dict, min_conf: float) -> bytes:
    """저장 규칙으로 원본을 검증하되 생략된 키와 추가 파라미터는 그대로 보낸다."""
    if not isinstance(config, dict) or config.get("config_version") is None:
        raise ValueError("저장된 ROI 버전이 없습니다.")
    updated_at = config.get("updated_at")
    if type(updated_at) is not int or updated_at <= 0:
        raise ValueError("updated_at은 양의 정수여야 합니다.")
    RoiSaveRequest.model_validate({
        "config_version": config["config_version"],
        "common": config.get("common"),
        "rois": config.get("rois"),
    })
    message = {
        "schema_version": "1.0",
        "camera_id": camera_id,
        "config_version": config["config_version"],
        "updated_at": updated_at,
        "common": {**config["common"], "min_conf": min_conf},
        "rois": config["rois"],
    }
    return json.dumps(message, ensure_ascii=False, allow_nan=False).encode("utf-8")


class RoiPublisher:
    """연결이 바뀌어도 대기 ID를 유지하고 매번 DB에서 최신 설정을 읽는다."""

    def __init__(self, engine: AsyncEngine, settings: RoiSettings):
        self.engine = engine
        self.settings = settings
        self._pending: set[str] = set()
        self._wake = asyncio.Event()
        self._failures: dict[str, str] = {}
        self._restore_error: str | None = None

    def notify(self, camera_id: str) -> None:
        """같은 카메라의 대기 중인 알림은 하나로 합친다."""
        self._pending.add(camera_id)
        self._wake.set()

    async def _restore_pending(self) -> bool:
        """접속 시 저장된 ID를 합쳐 커밋 직후 종료나 retained 유실을 복구한다."""
        try:
            async with self.engine.connect() as conn:
                camera_ids = await list_saved_camera_ids(conn)
        except Exception as e:
            reason = f"{type(e).__name__}: {e}"
            if reason != self._restore_error:
                if is_connection_error(e) or isinstance(e, PoolTimeout):
                    log.warning("ROI 복구 목록 조회 재시도: %s", reason)
                else:
                    log.exception("ROI 복구 목록 조회 오류, 재시도")
                self._restore_error = reason
            return False

        self._pending.update(camera_ids)
        self._restore_error = None
        log.info("ROI 복구 목록 조회 성공: 저장된 카메라 %d대", len(camera_ids))
        return True

    async def run(self, client: aiomqtt.Client) -> None:
        """연결당 한 작업에서 순차 발행한다. 재시도 대기 중에도 새 ID를 처리한다."""
        loop = asyncio.get_running_loop()
        retry_at: dict[str, float] = {}
        restore_at = loop.time()
        while True:
            # 목록 조회가 실패해도 R-02에서 받은 개별 알림은 계속 처리한다.
            if restore_at is not None and loop.time() >= restore_at:
                restore_at = None if await self._restore_pending() else loop.time() + RETRY_INTERVAL
            self._wake.clear()
            now = loop.time()
            ready = [key for key in self._pending if retry_at.get(key, 0) <= now]
            if not ready:
                deadlines = list(retry_at.values())
                if restore_at is not None:
                    deadlines.append(restore_at)
                try:
                    async with asyncio.timeout_at(min(deadlines, default=None)):
                        await self._wake.wait()
                except TimeoutError:
                    pass
                continue

            for camera_id in ready:
                # 조회 전에 제거해야 조회·발행 도중 들어온 새 저장 알림이 남는다.
                self._pending.remove(camera_id)
                retry_at.pop(camera_id, None)
                try:
                    retry = await self._publish_one(client, camera_id)
                except asyncio.CancelledError:
                    self.notify(camera_id)
                    raise
                if retry:
                    self._pending.add(camera_id)
                    retry_at[camera_id] = loop.time() + RETRY_INTERVAL

    async def _publish_one(self, client: aiomqtt.Client, camera_id: str) -> bool:
        """한 건의 실패를 격리하고 일시 장애일 때만 재시도를 요청한다."""
        version = None
        try:
            async with self.engine.connect() as conn:
                config = await get_saved_roi_config(conn, camera_id)
            if config is None or (isinstance(config, dict) and config.get("config_version") is None):
                log.debug("ROI 미등록 또는 시드 생략 camera_id=%s version=None", camera_id)
                self._failures.pop(camera_id, None)
                return False

            if isinstance(config, dict):
                version = config.get("config_version")
            try:
                payload = build_roi_message(camera_id, config, self.settings.min_conf_for(camera_id))
            except ValueError as e:
                self._warn(camera_id, version, f"저장 설정 손상: {e}")
                return False

            async with asyncio.timeout(PUBLISH_TIMEOUT):
                await client.publish(f"cctv/{camera_id}/config/roi", payload, qos=1, retain=True)
        except Exception as e:
            if is_connection_error(e) or isinstance(e, (PoolTimeout, aiomqtt.MqttError)):
                self._warn(camera_id, version, f"발행 재시도: {type(e).__name__} {e}")
                return True
            log.exception("ROI 발행 오류 camera_id=%s version=%s", camera_id, version)
            return False

        result = "복구" if self._failures.pop(camera_id, None) else "성공"
        log.info("ROI 브로커 발행 %s camera_id=%s version=%s", result, camera_id, version)
        return False

    def _warn(self, camera_id: str, version: int | None, reason: str) -> None:
        """같은 카메라에서 같은 장애가 계속될 때는 첫 경고만 남긴다."""
        if self._failures.get(camera_id) != reason:
            log.warning("ROI camera_id=%s version=%s %s", camera_id, version, reason)
            self._failures[camera_id] = reason
