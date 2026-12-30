"""녹화 반영 대기와 영상 상태 판정 검증. 가짜 시계와 녹화 목록을 쓴다."""

import asyncio

import pytest

from app.playback.client import PlaybackError
from app.playback.ranges import Span
from app.playback.service import RETENTION_MS, Clip, load_clip

END = 1_800_000_060_000
WINDOW = Span(END - 60_000, END)
FULL = [WINDOW]


def at(start, end):
    """재생 시작을 0으로 본 구간."""
    return Span(WINDOW.start_at + start, WINDOW.start_at + end)


def run(start, recordings, latency=0):
    """recordings(현재 시각)로 목록을 만든다. 시각은 재생 종료 기준이고 조회한 시각들도 반환한다."""
    clock, calls = [END + start], []

    class Client:
        async def recordings(self, camera_id, stream_path, window):
            assert (camera_id, stream_path, window) == ("cam1", "entrance", WINDOW)
            calls.append(clock[0] - END)
            clock[0] += latency
            return recordings(calls[-1])

    async def sleep(seconds):
        assert seconds > 0
        clock[0] += round(seconds * 1000)

    clip = asyncio.run(load_clip(Client(), "cam1", "entrance", WINDOW, now=lambda: clock[0], sleep=sleep))
    return clip, calls


def test_future_end_is_recording_without_request():
    assert run(-1, lambda _: FULL) == (Clip("recording"), [])


@pytest.mark.parametrize("start,ready_at,expected_calls", [
    pytest.param(0, 0, [0], id="already-there"),
    pytest.param(0, 900, [0, 500, 1000], id="late"),
    pytest.param(300, 2000, [300, 800, 1300, 1800, 2000], id="at-deadline"),
])
def test_waits_until_end_is_recorded(start, ready_at, expected_calls):
    partial = [at(0, 59_000)]
    clip, calls = run(start, lambda t: FULL if t >= ready_at else partial)
    assert clip == Clip("ready", FULL, [])
    assert calls == expected_calls


@pytest.mark.parametrize("start,expected_calls", [
    (0, [0, 500, 1000, 1500, 2000]), (1999, [1999, 2000]), (2000, [2000]), (3_600_000, [3_600_000]),
])
def test_missing_end_stops_at_fixed_deadline(start, expected_calls):
    clip, calls = run(start, lambda _: [at(0, 59_000)])
    assert clip == Clip("ready", [at(0, 59_000)], [at(59_000, 60_000)])
    assert calls == expected_calls


def test_slow_requests_do_not_extend_deadline():
    _, calls = run(0, lambda _: [], latency=900)
    assert calls == [0, 1400]


@pytest.mark.parametrize("recordings,gaps", [
    pytest.param([at(0, 20_000), at(20_000, 60_000)], [], id="split-without-gap"),
    pytest.param([at(0, 20_000), at(25_000, 60_000)], [at(20_000, 25_000)], id="middle-gap"),
    pytest.param([at(0, 60_000), at(10_000, 20_000)], [], id="contained"),
])
def test_end_recorded_is_ready_at_once(recordings, gaps):
    """구간이 나뉘거나 중간이 비어도 끝부분이 있으면 기다리지 않는다."""
    assert run(0, lambda _: recordings) == (Clip("ready", recordings, gaps), [0])


@pytest.mark.parametrize("age,status", [
    (2000, "unavailable"), (RETENTION_MS - 1, "unavailable"), (RETENTION_MS, "expired"), (RETENTION_MS + 1, "expired"),
])
def test_no_recordings(age, status):
    assert run(age, lambda _: []) == (Clip(status), [age])


def test_old_recording_still_there_is_ready():
    """보관 기간이 지났어도 아직 지워지지 않은 녹화는 재생할 수 있다."""
    assert run(RETENTION_MS, lambda _: FULL)[0].status == "ready"


def test_request_failure_is_not_unavailable():
    def fail(_):
        raise PlaybackError("Playback 연결 실패: ConnectError")

    with pytest.raises(PlaybackError):
        run(0, fail)
