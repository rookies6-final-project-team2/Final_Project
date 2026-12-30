"""수집 서버 MediaMTX Playback API에서 녹화 목록을 조회한다."""

import logging

import httpx

from app.config import PlaybackSettings
from app.playback.ranges import Span
from app.playback.timebase import engine_span, playback_time

# httpx는 INFO 로그에 요청 주소 전체를 남긴다. 내부 주소가 백엔드 로그에 남지 않게 한다.
logging.getLogger("httpx").setLevel(logging.WARNING)

NO_RECORDINGS = "no recording segments found"
CONNECT_TIMEOUT = 1.0  # 꺼진 서버는 응답이 없다. 상세 화면이 오래 기다리지 않게 연결만 짧게 제한한다.


class PlaybackError(Exception):
    """녹화 목록을 확인하지 못했다. 녹화가 없는 경우와 구분한다."""


class PlaybackClient:
    def __init__(self, settings: PlaybackSettings, transport: httpx.AsyncBaseTransport | None = None):
        self._settings = settings
        timeout = httpx.Timeout(settings.timeout, connect=min(CONNECT_TIMEOUT, settings.timeout))
        self._http = httpx.AsyncClient(
            base_url=settings.base_url, auth=settings.auth, timeout=timeout, transport=transport
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def recordings(self, camera_id: str, stream_path: str, window: Span) -> list[Span]:
        """window와 겹치는 /list 항목을 엔진 시각으로 바꿔 반환한다. 녹화가 없으면 빈 목록이다.

        항목을 합치거나 자르지 않는다. 범위 제한과 빈 구간 제거는 partition이 맡는다.
        """
        offset = self._settings.offset_ms(camera_id)
        params = {
            "path": stream_path,
            "start": playback_time(window.start_at, offset),
            "end": playback_time(window.end_at, offset),
        }
        try:
            res = await self._http.get("/list", params=params)
        except httpx.HTTPError as e:
            # 예외 원문에는 내부 주소가 들어갈 수 있어 종류만 남긴다.
            raise PlaybackError(f"Playback 연결 실패: {type(e).__name__}") from None

        try:
            body = res.json()
            # 주소가 잘못돼도 404가 오므로 MediaMTX의 녹화 없음 응답인지 본문까지 확인한다.
            if res.status_code == 404 and body["error"] == NO_RECORDINGS:
                return []
            if res.status_code == 200 and isinstance(body, list):
                return [engine_span(item["start"], item["duration"], offset) for item in body]
        except (ValueError, TypeError, KeyError, OverflowError):
            pass
        raise PlaybackError(f"Playback 응답 오류: HTTP {res.status_code}")
