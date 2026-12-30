"""이벤트 재생 범위의 녹화 반영을 기다리고 영상 상태를 판정한다."""

import asyncio
from dataclasses import dataclass, field

from app.clock import now_ms
from app.playback.client import PlaybackClient
from app.playback.ranges import Span, partition

POLL_MS = 500
WAIT_MS = 2_000
RETENTION_MS = 5 * 24 * 60 * 60 * 1000  # 수집 서버 mediamtx.yml의 recordDeleteAfter


@dataclass(frozen=True)
class Clip:
    """segments와 gaps는 ready일 때만 채운다. 확정되지 않은 공백을 녹화 누락으로 보이지 않게 한다."""

    status: str  # recording | ready | expired | unavailable, 조회 실패는 호출한 쪽에서 error
    segments: list[Span] = field(default_factory=list)
    gaps: list[Span] = field(default_factory=list)


async def load_clip(
    client: PlaybackClient, camera_id: str, stream_path: str, window: Span, *, now=now_ms, sleep=asyncio.sleep
) -> Clip:
    """재생 범위의 영상 상태를 반환한다. 녹화 목록을 조회하지 못하면 PlaybackError가 난다."""
    if window.end_at > now():
        return Clip("recording")

    # 기한은 재생 종료 시각 기준으로 고정한다. 지난 이벤트는 한 번만 조회한다.
    deadline = window.end_at + WAIT_MS
    while True:
        segments, gaps = partition(window, await client.recordings(camera_id, stream_path, window))
        remaining = deadline - now()
        # 구간이 겹칠 수 있어 마지막 항목이 아닌 전체에서 끝부분을 찾는다.
        if remaining <= 0 or any(s.end_at == window.end_at for s in segments):
            break
        await sleep(min(POLL_MS, remaining) / 1000)

    if segments:
        return Clip("ready", segments, gaps)
    return Clip("expired" if window.end_at <= now() - RETENTION_MS else "unavailable")
