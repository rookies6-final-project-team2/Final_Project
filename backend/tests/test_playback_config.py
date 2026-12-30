"""Playback 환경변수와 엔진·녹화 시각 변환 검증."""

import pytest

from app.config import PlaybackSettings
from app.playback.ranges import Span, event_window, partition
from app.playback.timebase import engine_span, playback_time

KEYS = ("BASE_URL", "USERNAME", "PASSWORD", "TIMEOUT_SECONDS", "OFFSETS_MS")


@pytest.mark.parametrize("empty", [False, True], ids=["unset", "empty"])
def test_defaults(monkeypatch, empty):
    """Compose는 지정하지 않은 변수를 빈 값으로 넘기므로 미설정과 같아야 한다."""
    for key in KEYS:
        if empty:
            monkeypatch.setenv("PLAYBACK_" + key, "")
        else:
            monkeypatch.delenv("PLAYBACK_" + key, raising=False)
    assert PlaybackSettings.from_env() == PlaybackSettings("http://127.0.0.1:9996", 3, {}, None)


def test_custom_settings(monkeypatch):
    # 540은 0이 아닌 보정값의 예시다. cam1 · cam2의 실제 보정값은 0이다.
    values = ("https://video.example.com/playback/", "reader", "test-secret", "1.5", '{"cam9":540,"cam-01":-30}')
    for key, value in zip(KEYS, values):
        monkeypatch.setenv("PLAYBACK_" + key, value)
    settings = PlaybackSettings.from_env()
    assert settings.base_url == "https://video.example.com/playback"
    assert settings.auth == ("reader", "test-secret")
    assert settings.timeout == 1.5
    assert [settings.offset_ms(c) for c in ("cam9", "cam-01", "cam1")] == [540, -30, 0]
    assert "test-secret" not in repr(settings)


@pytest.mark.parametrize("key,value", [
    ("BASE_URL", "rtsp://host"), ("BASE_URL", "http:///list"), ("BASE_URL", "http://reader:test-secret@host"),
    ("USERNAME", "reader"), ("PASSWORD", "test-secret"),
    ("TIMEOUT_SECONDS", "0"), ("TIMEOUT_SECONDS", "nan"), ("TIMEOUT_SECONDS", "inf"), ("TIMEOUT_SECONDS", "abc"),
    ("OFFSETS_MS", "{"), ("OFFSETS_MS", "[]"), ("OFFSETS_MS", '{"CAM1":540}'), ("OFFSETS_MS", '{"cam1":1.5}'),
])
def test_invalid_settings(monkeypatch, key, value):
    for name in KEYS:
        monkeypatch.delenv("PLAYBACK_" + name, raising=False)
    monkeypatch.setenv("PLAYBACK_" + key, value)
    with pytest.raises(RuntimeError, match="PLAYBACK_" + key) as error:
        PlaybackSettings.from_env()
    assert "test-secret" not in str(error.value)


@pytest.mark.parametrize("offset,expected", [
    (0, "2024-01-01T00:00:00.123Z"), (540, "2024-01-01T00:00:00.663Z"), (-130, "2023-12-31T23:59:59.993Z"),
])
def test_round_trip(offset, expected):
    ts = 1704067200123
    assert playback_time(ts, offset) == expected
    assert engine_span(expected, 1, offset) == Span(ts, ts + 1000)


@pytest.mark.parametrize("start,duration,expected", [
    pytest.param("1970-01-01T09:00:25.5+09:00", 10.5, Span(25500, 36000), id="timezone"),
    pytest.param("1970-01-01T00:00:20.000437Z", 9.999963, Span(20001, 30000), id="start-up-end-down"),
    pytest.param("1970-01-01T00:00:03.770748Z", 18.554251999999998, Span(3771, 22325), id="float-error"),
])
def test_engine_span(start, duration, expected):
    assert engine_span(start, duration, 0) == expected


@pytest.mark.parametrize("start", ["1970-01-01T00:00:00", "1970-02-30T00:00:00Z", "bad"])
def test_invalid_start(start):
    with pytest.raises(ValueError):
        engine_span(start, 1, 0)


@pytest.mark.parametrize("next_start,gaps", [("20.540", []), ("20.541", [Span(20000, 20001)])])
def test_split_recordings_with_offset(next_start, gaps):
    """맞닿은 두 항목은 가짜 공백 없이 나뉘고 실제 1ms 공백은 남는다. 길이 0인 항목은 빠진다."""
    window = event_window(10000, 40000, 50000)
    recordings = [
        engine_span("1970-01-01T00:00:00.540Z", 20, 540),
        engine_span(f"1970-01-01T00:00:{next_start}Z", 40, 540),
        engine_span("1970-01-01T00:01:00.540Z", 0, 540),
    ]
    second = Span(20000 + (len(gaps) > 0), 60000)
    assert partition(window, recordings) == ([Span(0, 20000), second], gaps)
