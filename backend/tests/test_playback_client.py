"""MediaMTX /list 조회 검증. 실제 서버 대신 httpx.MockTransport를 쓴다."""

import asyncio
import logging

import httpx
import pytest

from app.config import PlaybackSettings
from app.playback.client import PlaybackClient, PlaybackError
from app.playback.ranges import Span

WINDOW = Span(0, 60_000)


def fetch(handler, *, camera_id="cam1", window=WINDOW, offsets=None, auth=None):
    async def main():
        settings = PlaybackSettings("http://mediamtx:9996/base", 3, offsets or {}, auth)
        client = PlaybackClient(settings, httpx.MockTransport(handler))
        try:
            return await client.recordings(camera_id, "site/entrance", window)
        finally:
            await client.aclose()

    return asyncio.run(main())


def entry(start, duration):
    return {"start": start, "duration": duration, "url": "http://mediamtx:9996/get?path=site"}


def test_request():
    """camera_id가 아닌 stream_path를 보내고 보정값은 해당 카메라에만 더한다."""
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=[])

    day_end = 1_704_067_199_900  # 2023-12-31T23:59:59.900Z
    fetch(handler, camera_id="cam9", window=Span(day_end, day_end + 1000), offsets={"cam9": 540}, auth=("reader", "pw"))
    fetch(handler, camera_id="cam1", offsets={"cam9": 540})

    assert seen[0].url.path == "/base/list"
    assert dict(seen[0].url.params) == {
        "path": "site/entrance", "start": "2024-01-01T00:00:00.440Z", "end": "2024-01-01T00:00:01.440Z",
    }
    assert seen[0].headers["authorization"].startswith("Basic ")
    assert seen[1].url.params["start"] == "1970-01-01T00:00:00.000Z"
    assert "authorization" not in seen[1].headers
    timeout = seen[0].extensions["timeout"]
    assert (timeout["connect"], timeout["read"]) == (1, 3)  # 꺼진 서버는 1초 안에 포기한다


def test_entries_are_kept():
    """맞닿은 항목도 합치지 않고 보정값만 되돌린다. 정수 길이도 받는다."""
    body = [entry("1970-01-01T09:00:00.54+09:00", 20), entry("1970-01-01T09:00:20.54+09:00", 40.5)]
    result = fetch(lambda _: httpx.Response(200, json=body), offsets={"cam1": 540})
    assert result == [Span(0, 20_000), Span(20_000, 60_500)]


@pytest.mark.parametrize("response", [
    httpx.Response(200, json=[]),
    httpx.Response(404, json={"status": "error", "error": "no recording segments found"}),
], ids=["empty-list", "mediamtx-404"])
def test_no_recordings(response):
    assert fetch(lambda _: response) == []


@pytest.mark.parametrize("status,content", [
    pytest.param(404, b"404 page not found", id="wrong-address"),
    pytest.param(404, b'{"status":"error","error":"other"}', id="other-404"),
    pytest.param(404, b"[]", id="404-list"),
    pytest.param(400, b'{"status":"error","error":"path not configured"}', id="unknown-path"),
    pytest.param(401, b'{"status":"error","error":"authentication error"}', id="unauthorized"),
    pytest.param(500, b'{"status":"error","error":"invalid file"}', id="server-error"),
    pytest.param(302, b"[]", id="redirect"),
    pytest.param(200, b"<html></html>", id="not-json"),
    pytest.param(200, b"{}", id="not-list"),
    pytest.param(200, b"[null]", id="not-object"),
    pytest.param(200, b'[{"start":"1970-01-01T00:00:00Z"}]', id="no-duration"),
    pytest.param(200, b'[{"start":"1970-01-01T00:00:00","duration":1}]', id="no-timezone"),
    pytest.param(200, b'[{"start":"1970-01-01T00:00:00Z","duration":"1"}]', id="text-duration"),
    pytest.param(200, b'[{"start":"1970-01-01T00:00:00Z","duration":1e100}]', id="huge-duration"),
])
def test_bad_response(status, content):
    """조회 실패나 손상된 응답을 녹화 없음으로 바꾸지 않는다."""
    with pytest.raises(PlaybackError, match=str(status)):
        fetch(lambda _: httpx.Response(status, content=content))


@pytest.mark.parametrize("error", [httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError])
def test_connection_failure(error):
    def handler(request):
        raise error("http://mediamtx:9996 failed", request=request)

    with pytest.raises(PlaybackError, match=error.__name__) as caught:
        fetch(handler)
    assert "mediamtx" not in str(caught.value)


def test_address_is_not_logged(caplog):
    with caplog.at_level(logging.INFO):
        fetch(lambda _: httpx.Response(200, json=[entry("1970-01-01T00:00:00Z", 1)]), auth=("reader", "test-secret"))
    assert "mediamtx" not in caplog.text and "test-secret" not in caplog.text
