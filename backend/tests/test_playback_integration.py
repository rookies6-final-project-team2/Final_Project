"""실제 MediaMTX의 /list와 E-02 응답을 대조한다 (#277).

DATABASE_URL(마이그레이션한 DB)과 TEST_PLAYBACK_URL이 필요하고 없으면 건너뛴다. 이미 저장된 녹화를 읽기만 한다.
경로는 TEST_PLAYBACK_PATH(기본 cam1)다. 녹화에서 알맞은 지점을 찾지 못한 시험도 이유를 남기고 건너뛴다.
기대값은 app.playback을 쓰지 않고 원본 /list에서 따로 계산한다.
"""

import json
import os
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest

from app.config import PlaybackSettings
from app.main import app
from app.playback.client import PlaybackClient
from tests.test_events_api import Ctx, run

URL = os.environ.get("TEST_PLAYBACK_URL", "").rstrip("/")
PATH = os.environ.get("TEST_PLAYBACK_PATH") or "cam1"
pytestmark = pytest.mark.skipif(
    not (os.environ.get("DATABASE_URL") and URL), reason="DATABASE_URL 또는 TEST_PLAYBACK_URL 없음"
)

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MARGIN = 20_000


def iso(ms: int) -> str:
    return (EPOCH + timedelta(milliseconds=ms)).strftime("%Y-%m-%dT%H:%M:%S.") + f"{ms % 1000:03d}Z"


def raw_list(**params) -> list[tuple[int, int]]:
    """원본 항목을 (시작 올림, 끝 내림) 밀리초로 바꾼다. 녹화가 없으면 빈 목록."""
    res = httpx.get(f"{URL}/list", params={"path": PATH, **params}, timeout=30)
    if res.status_code == 404 and "no recording segments found" in res.text:
        return []
    assert res.status_code == 200, res.text
    out = []
    for item in json.loads(res.text, parse_float=Decimal):
        start_us = (datetime.fromisoformat(item["start"]) - EPOCH) // timedelta(microseconds=1)
        end_us = start_us + round(Decimal(item["duration"]) * 1_000_000)
        out.append((-(-start_us // 1000), end_us // 1000))
    return out


def get_video(start: int, duration_ms: int) -> httpx.Response:
    params = {"path": PATH, "start": iso(start), "duration": f"{duration_ms / 1000:.3f}", "format": "fmp4"}
    return httpx.get(f"{URL}/get", params=params, timeout=30)


@pytest.fixture(scope="module")
def entries():
    """전체 녹화 목록. 하나의 항목이 이어서 재생할 수 있는 범위다."""
    found = raw_list()
    assert found, f"{PATH} 녹화가 없습니다."
    return found


def e02_clip(start: int, end: int) -> dict:
    """재생 범위가 [start, end)인 임시 이벤트를 만들어 E-02의 clip을 받고 원본 /list와 대조한다."""
    result = {}

    async def fn(c: Ctx):
        event_id = await c.add_event(1, start + 10_000, ended_at=end - 10_000, state="end")
        app.state.playback = PlaybackClient(PlaybackSettings(URL, 3, {}, None))
        try:
            began = time.perf_counter()
            res = await c.get(f"/api/v1/events/{event_id}")
            result["elapsed"] = time.perf_counter() - began
        finally:
            await app.state.playback.aclose()
        assert res.status_code == 200, res.text
        result["clip"] = res.json()["clip"]

    run(fn, stream_path=PATH)

    clip = result["clip"]
    assert (clip["start_at"], clip["end_at"], clip["url"]) == (start, end, None)
    segments = [(s["start_at"], s["end_at"]) for s in clip["segments"]]
    assert segments == raw_list(start=iso(start), end=iso(end))

    gaps, cursor = [], start
    for a, b in segments:
        if a > cursor:
            gaps.append((cursor, a))
        cursor = max(cursor, b)
    if segments and cursor < end:
        gaps.append((cursor, end))
    assert [(g["start_at"], g["end_at"]) for g in clip["gaps"]] == gaps

    print(f"\n{PATH} {iso(start)} ~ {iso(end)} {clip['status']} {result['elapsed']:.2f}s")
    print("  구간", [(a - start, b - start) for a, b in segments], "공백", [(a - start, b - start) for a, b in gaps])
    return {"status": clip["status"], "segments": segments, "gaps": gaps}


def restart(entries) -> tuple[int, int]:
    """가장 최근 재시작 지점의 (이전 항목 끝, 다음 항목 시작)."""
    for (a1, b1), (a2, b2) in reversed(list(zip(entries, entries[1:]))):
        if b1 - a1 > MARGIN and b2 - a2 > MARGIN + 5_000:
            return b1, a2
    pytest.skip("재시작으로 나뉜 녹화가 없음")


def test_continuous(entries):
    a, b = max(entries, key=lambda e: e[1] - e[0])
    if b - a < 120_000:
        pytest.skip("2분 넘게 이어진 녹화가 없음")
    start = (a + b) // 2
    clip = e02_clip(start, start + 60_000)
    assert clip == {"status": "ready", "segments": [(start, start + 60_000)], "gaps": []}


def test_file_rotation_is_one_segment(entries):
    """녹화 파일은 1시간마다 바뀐다. 62분 범위에는 파일 경계가 반드시 있지만 한 구간이어야 한다."""
    a, b = max(entries, key=lambda e: e[1] - e[0])
    if b - a < 65 * 60_000:
        pytest.skip("65분 넘게 이어진 녹화가 없음")
    start = a + 60_000
    end = start + 62 * 60_000
    assert e02_clip(start, end) == {"status": "ready", "segments": [(start, end)], "gaps": []}


def test_restart_is_two_segments(entries):
    prev_end, next_start = restart(entries)
    start, end = prev_end - MARGIN, next_start + MARGIN
    clip = e02_clip(start, end)
    assert clip["status"] == "ready"
    assert clip["segments"] == [(start, prev_end), (next_start, end)]

    # /get은 재시작 지점에서 오류 없이 끊긴다. 전체를 요청해도 첫 구간만 온다.
    first, whole = get_video(start, prev_end - start), get_video(start, end - start)
    assert (first.status_code, whole.status_code) == (200, 200)
    assert whole.content == first.content

    # 둘째 구간은 E-02가 준 시작값으로 재생된다. 1ms라도 앞서면 직전 파일부터 읽어 404다.
    assert get_video(next_start, 2_000).status_code == 200
    if prev_end < next_start:
        assert get_video(next_start - 1, 2_000).status_code == 404


def test_no_recording(entries):
    prev_end, next_start = restart(entries)
    if next_start - prev_end < 60_000:
        pytest.skip("1분 넘는 녹화 공백이 없음")
    middle = (prev_end + next_start) // 2
    clip = e02_clip(middle - 15_000, middle + 15_000)
    assert clip["status"] in ("unavailable", "expired")
    assert (clip["segments"], clip["gaps"]) == ([], [])
