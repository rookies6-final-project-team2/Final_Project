"""오류 응답 형식 테스트 (DB 불필요). 기준: API 설계서 v0.7 보완 2.3.

모든 오류가 {"error": {"code", "message"}}이고, 잘못된 쿼리는 400 INVALID_PARAMETER인지 본다.
쿼리 검증은 DB 조회 전에 끝나므로 DB 없이 확인할 수 있다.
"""

import asyncio

import httpx
import pytest
from fastapi import FastAPI

from app.api.errors import install_error_handlers
from app.main import app


def get(path: str, target: FastAPI = app, method: str = "GET") -> httpx.Response:
    async def main():
        transport = httpx.ASGITransport(app=target, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path)

    return asyncio.run(main())


def assert_error(res: httpx.Response, status: int, code: str) -> None:
    assert res.status_code == status
    body = res.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]


@pytest.mark.parametrize(
    "query",
    [
        "size=0",
        "size=101",
        "size=abc",
        "sort=x",
        "type=x",
        "type=intrusion&type=x",
        "review_status=x",
        "priority=HIGH",
        "label=x",
        "state=x",
        "clip_status=x",
        "from=abc",
        "from=5&to=1",
        "updated_since=1.5",
        "include_total=maybe",
        "camera_id=CAM1",
        "cursor=abc",
        "cursor=eyJ2IjoxLCJzIjoiYXNjIiwiayI6WzEsIjNmMWMyYTllLTZiMWQtNGMzZS05YTUxLTJkN2MwZjhlNGIxMSJdfQ",
    ],
)
def test_invalid_event_query_is_400(query):
    assert_error(get(f"/api/v1/events?{query}"), 400, "INVALID_PARAMETER")


def test_invalid_stream_camera_id_is_400():
    assert_error(get("/api/v1/stream?camera_id=Bad_Id"), 400, "INVALID_PARAMETER")


def test_unknown_path_and_method_are_wrapped():
    assert_error(get("/api/v1/nope"), 404, "NOT_FOUND")
    assert_error(get("/api/v1/events", method="POST"), 405, "METHOD_NOT_ALLOWED")


def test_unhandled_exception_is_500_without_details():
    test_app = FastAPI()
    install_error_handlers(test_app)

    @test_app.get("/boom")
    async def boom():
        raise RuntimeError("secret detail")

    res = get("/boom", target=test_app)
    assert_error(res, 500, "INTERNAL_ERROR")
    assert "secret" not in res.text
