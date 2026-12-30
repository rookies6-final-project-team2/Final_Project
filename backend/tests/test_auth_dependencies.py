"""세션 쿠키 인증과 역할별 접근 권한을 외부 DB 없이 검증한다."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import Depends, FastAPI, Request
import httpx
from sqlalchemy.ext.asyncio import AsyncConnection

from app.api import dependencies
from app.api.errors import ApiError, install_error_handlers
from app.config import SessionSettings
from app.security import hash_session_id


@pytest.fixture
def lookup(monkeypatch):
    query = AsyncMock(spec=dependencies.get_operator_by_session_hash, return_value=None)
    monkeypatch.setattr(dependencies, "get_operator_by_session_hash", query)
    return query


@pytest.fixture
def app():
    """운영 앱의 시작 절차 없이 요청에 필요한 설정과 연결만 준비한다."""
    test_app = FastAPI()
    test_app.state.session_settings = SessionSettings(
        idle_timeout_ms=1_800_000,
        absolute_timeout_ms=28_800_000,
        cookie_name="test_session",
        cookie_secure=False,
        cookie_samesite="lax",
    )
    engine = MagicMock()
    engine.connect.return_value.__aenter__.return_value = AsyncMock(spec=AsyncConnection)
    test_app.state.engine = engine
    return test_app


def make_request(app, cookie):
    headers = [] if cookie is None else [(b"cookie", cookie.encode("ascii"))]
    return Request({"type": "http", "app": app, "headers": headers})


@pytest.mark.parametrize(
    "cookie",
    [
        pytest.param(None, id="missing"),
        pytest.param("test_session=", id="empty"),
        pytest.param("session_id=wrong-cookie", id="unconfigured-name"),
    ],
)
def test_get_current_user_without_cookie(app, lookup, cookie):
    request = make_request(app, cookie)

    with pytest.raises(ApiError) as exc:
        asyncio.run(dependencies.get_current_user(request))

    assert exc.value.status_code == 401
    assert exc.value.code == "UNAUTHORIZED"
    assert exc.value.message == "로그인이 필요합니다."
    app.state.engine.connect.assert_not_called()
    lookup.assert_not_awaited()


@pytest.mark.parametrize("role", ["OPERATOR", "RESPONDER"])
def test_get_current_user_uses_configured_cookie_hash(app, lookup, role):
    request = make_request(app, "session_id=ignored; test_session=test-token")
    user = {"user_id": "u1", "name": "홍길동", "role": role}
    lookup.return_value = user

    result = asyncio.run(dependencies.get_current_user(request))

    assert result == user
    context = app.state.engine.connect.return_value
    lookup.assert_awaited_once_with(
        context.__aenter__.return_value,
        hash_session_id("test-token"),
        app.state.session_settings,
    )
    context.__aexit__.assert_awaited_once()


def test_get_current_user_invalid_or_expired_session(app, lookup):
    request = make_request(app, "test_session=expired-token")
    lookup.return_value = None

    with pytest.raises(ApiError) as exc:
        asyncio.run(dependencies.get_current_user(request))

    assert exc.value.status_code == 401
    assert exc.value.code == "UNAUTHORIZED"
    assert exc.value.message == "세션이 만료되었거나 유효하지 않습니다."
    lookup.assert_awaited_once()
    app.state.engine.connect.return_value.__aexit__.assert_awaited_once()


def test_get_current_user_releases_connection_on_query_error(app, lookup):
    request = make_request(app, "test_session=test-token")
    lookup.side_effect = RuntimeError("조회 실패")

    with pytest.raises(RuntimeError, match="조회 실패"):
        asyncio.run(dependencies.get_current_user(request))

    app.state.engine.connect.return_value.__aexit__.assert_awaited_once()


@pytest.mark.parametrize(
    "guard, role",
    [
        (dependencies.require_operator, "OPERATOR"),
        (dependencies.require_responder, "RESPONDER"),
    ],
)
def test_matching_role_returns_user(guard, role):
    user = {"user_id": "u1", "name": "홍길동", "role": role}
    assert asyncio.run(guard(user)) == user


@pytest.mark.parametrize(
    "guard, role, message",
    [
        (dependencies.require_operator, "RESPONDER", "관제요원 권한이 필요합니다."),
        (dependencies.require_operator, "UNKNOWN", "관제요원 권한이 필요합니다."),
        (dependencies.require_responder, "OPERATOR", "출동요원 권한이 필요합니다."),
        (dependencies.require_responder, "UNKNOWN", "출동요원 권한이 필요합니다."),
    ],
)
def test_wrong_role_is_forbidden(guard, role, message):
    user = {"user_id": "u1", "name": "홍길동", "role": role}

    with pytest.raises(ApiError) as exc:
        asyncio.run(guard(user))

    assert exc.value.status_code == 403
    assert exc.value.code == "FORBIDDEN"
    assert exc.value.message == message


@pytest.mark.parametrize(
    "path, role, status_code",
    [
        ("/operator", None, 401),
        ("/operator", "OPERATOR", 200),
        ("/operator", "RESPONDER", 403),
        ("/responder", None, 401),
        ("/responder", "OPERATOR", 403),
        ("/responder", "RESPONDER", 200),
    ],
)
def test_protected_route_dependencies(app, lookup, path, role, status_code):
    """테스트 전용 경로에서 Depends가 인증과 권한 검사를 연결하는지 검증한다."""
    install_error_handlers(app)

    @app.get("/operator")
    async def operator_route(user=Depends(dependencies.require_operator)):
        return user

    @app.get("/responder")
    async def responder_route(user=Depends(dependencies.require_responder)):
        return user

    headers = {}
    if role is not None:
        headers["Cookie"] = "test_session=test-token"
        lookup.return_value = {"user_id": "u1", "name": "홍길동", "role": role}

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test"
        ) as client:
            return await client.get(path, headers=headers)

    response = asyncio.run(run())
    assert response.status_code == status_code
    if role is None:
        lookup.assert_not_awaited()
        assert response.json()["error"]["code"] == "UNAUTHORIZED"
    else:
        lookup.assert_awaited_once()
        if status_code == 403:
            assert response.json()["error"]["code"] == "FORBIDDEN"
        else:
            assert response.json() == lookup.return_value
