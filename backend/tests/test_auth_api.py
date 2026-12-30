"""A-01~04 인증 API. 실제 라우터와 오류 핸들러를 사용하고 DB 호출을 대체한다."""

import asyncio
from dataclasses import replace
from http.cookies import SimpleCookie
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from app.api import auth, dependencies
from app.config import SessionSettings
from app.main import app
from app.security import hash_session_id


PREFIX = "/api/v1/auth"
COOKIE = "test_session"
TOKEN = "test-session-token"
TOKEN_HASH = hash_session_id(TOKEN)
CREDENTIALS = {"login_id": "operator001", "password": "test-password"}
USER = {"user_id": "u1", "name": "김관제", "role": "OPERATOR"}


@pytest.fixture
def api(monkeypatch):
    """lifespan 없이 읽기 연결과 쓰기 트랜잭션을 구분해 준비한다."""
    settings = SessionSettings(
        idle_timeout_ms=1_800_000,
        absolute_timeout_ms=28_800_000,
        cookie_name=COOKIE,
        cookie_secure=False,
        cookie_samesite="lax",
    )
    engine = MagicMock()
    read = AsyncMock(spec=AsyncConnection)
    write = AsyncMock(spec=AsyncConnection)
    engine.connect.return_value.__aenter__.return_value = read
    engine.begin.return_value.__aenter__.return_value = write
    monkeypatch.setattr(app.state, "engine", engine, raising=False)
    monkeypatch.setattr(app.state, "session_settings", settings, raising=False)

    account = dict(USER, login_id="operator001", password_hash="test-hash")
    mocks = SimpleNamespace(
        read=read,
        write=write,
        settings=settings,
        login=AsyncMock(return_value=account),
        lookup=AsyncMock(return_value=USER.copy()),
        verify=MagicMock(return_value=True),
        generate=MagicMock(return_value=TOKEN),
        create=AsyncMock(return_value=True),
        clear=AsyncMock(return_value=True),
        renew=AsyncMock(return_value=True),
    )
    monkeypatch.setattr(auth, "get_operator_by_login_id", mocks.login)
    monkeypatch.setattr(dependencies, "get_operator_by_session_hash", mocks.lookup)
    monkeypatch.setattr(auth, "verify_password", mocks.verify)
    monkeypatch.setattr(auth, "generate_session_id", mocks.generate)
    monkeypatch.setattr(auth, "create_session", mocks.create)
    monkeypatch.setattr(auth, "clear_session", mocks.clear)
    monkeypatch.setattr(auth, "renew_session_db", mocks.renew)
    return mocks


def client():
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="https://test.example",
    )


def request(method, path, *, token=None, **kwargs):
    async def run():
        async with client() as session:
            if token is not None:
                session.cookies.set(COOKIE, token)
            return await session.request(method, PREFIX + path, **kwargs)

    return asyncio.run(run())


def assert_error(response, status, code):
    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code
    assert error["message"]


def assert_no_content(response):
    assert response.status_code == 204
    assert response.content == b""


@pytest.mark.parametrize(
    "login_id, role",
    [("operator001", "OPERATOR"), ("responder001", "RESPONDER")],
)
def test_login_success(api, login_id, role):
    api.login.return_value.update(login_id=login_id, role=role)
    body = {"login_id": f"  {login_id}  ", "password": " keep spaces "}

    response = request("POST", "/login", json=body)

    assert response.status_code == 200
    assert response.json() == dict(USER, role=role)
    api.login.assert_awaited_once_with(api.read, login_id)
    api.verify.assert_called_once_with(body["password"], "test-hash")
    api.generate.assert_called_once_with()
    api.create.assert_awaited_once_with(api.write, "u1", TOKEN_HASH, api.settings)
    cookie = SimpleCookie(response.headers["set-cookie"])[COOKIE]
    assert cookie.value == TOKEN
    assert cookie["httponly"]
    assert not cookie["secure"]
    assert cookie["samesite"].lower() == "lax"
    assert cookie["path"] == "/"
    assert not cookie["max-age"] and not cookie["expires"]


@pytest.mark.parametrize("samesite", ["strict", "none"])
def test_login_secure_cookie(api, samesite):
    app.state.session_settings = replace(
        api.settings, cookie_secure=True, cookie_samesite=samesite
    )
    response = request("POST", "/login", json=CREDENTIALS)

    assert response.status_code == 200
    cookie = SimpleCookie(response.headers["set-cookie"])[COOKIE]
    assert cookie["secure"] and cookie["httponly"]
    assert cookie["samesite"].lower() == samesite


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"password": "test"}, id="missing-login-id"),
        pytest.param({"login_id": "operator001"}, id="missing-password"),
        pytest.param(dict(CREDENTIALS, login_id=""), id="empty-login-id"),
        pytest.param(dict(CREDENTIALS, login_id="   "), id="blank-login-id"),
        pytest.param(dict(CREDENTIALS, password=""), id="empty-password"),
        pytest.param(dict(CREDENTIALS, password=None), id="null-password"),
    ],
)
def test_login_invalid_request(api, body):
    response = request("POST", "/login", json=body)

    assert_error(response, 400, "INVALID_PARAMETER")
    api.login.assert_not_awaited()
    api.create.assert_not_awaited()
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize(
    "reason, verification_result",
    [
        ("wrong-password", False),
        ("unknown-user", False),
        ("missing-hash", False),
        ("empty-hash", False),
        pytest.param("unknown-user", True, id="unknown-user-dummy-matches"),
        pytest.param("missing-hash", True, id="missing-hash-dummy-matches"),
        pytest.param("empty-hash", True, id="empty-hash-dummy-matches"),
    ],
)
def test_login_rejected(api, reason, verification_result):
    if reason == "unknown-user":
        api.login.return_value = None
    elif reason == "missing-hash":
        api.login.return_value["password_hash"] = None
    elif reason == "empty-hash":
        api.login.return_value["password_hash"] = ""
    api.verify.return_value = verification_result
    expected_hash = "test-hash" if reason == "wrong-password" else auth.DUMMY_PASSWORD_HASH

    response = request("POST", "/login", json=CREDENTIALS)

    api.verify.assert_called_once_with(CREDENTIALS["password"], expected_hash)
    assert_error(response, 401, "UNAUTHORIZED")
    assert response.json()["error"]["message"] == "아이디 또는 비밀번호가 일치하지 않습니다."
    api.generate.assert_not_called()
    api.create.assert_not_awaited()
    assert "set-cookie" not in response.headers


def test_login_session_creation_failed(api):
    api.create.return_value = False
    response = request("POST", "/login", json=CREDENTIALS)

    api.create.assert_awaited_once_with(api.write, "u1", TOKEN_HASH, api.settings)
    assert_error(response, 401, "UNAUTHORIZED")
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("cleared", [True, False])
def test_logout_deletes_cookie_even_if_already_cleared(api, cleared):
    api.clear.return_value = cleared
    response = request("POST", "/logout", token=TOKEN)

    assert_no_content(response)
    api.clear.assert_awaited_once_with(api.write, TOKEN_HASH)
    cookie = SimpleCookie(response.headers["set-cookie"])[COOKIE]
    assert cookie["max-age"] == "0"
    assert cookie["path"] == "/"


@pytest.mark.parametrize("token", [None, ""])
def test_logout_without_session(api, token):
    response = request("POST", "/logout", token=token)

    assert_no_content(response)
    api.clear.assert_not_awaited()
    assert SimpleCookie(response.headers["set-cookie"])[COOKIE]["max-age"] == "0"


@pytest.mark.parametrize("role", ["OPERATOR", "RESPONDER"])
def test_me_only_returns_public_fields(api, role):
    api.lookup.return_value = dict(
        USER, role=role, password_hash="hidden", session_id_hash=TOKEN_HASH
    )
    response = request("GET", "/me", token=TOKEN)

    assert response.status_code == 200
    assert response.json() == dict(USER, role=role)
    api.lookup.assert_awaited_once_with(api.read, TOKEN_HASH, api.settings)
    api.renew.assert_not_awaited()


@pytest.mark.parametrize("method, path", [("GET", "/me"), ("POST", "/session/renew")])
@pytest.mark.parametrize("token", [None, ""])
def test_missing_session(api, method, path, token):
    response = request(method, path, token=token)

    assert_error(response, 401, "UNAUTHORIZED")
    api.lookup.assert_not_awaited()
    api.renew.assert_not_awaited()


def test_me_invalid_session(api):
    api.lookup.return_value = None
    response = request("GET", "/me", token=TOKEN)

    assert_error(response, 401, "UNAUTHORIZED")
    api.lookup.assert_awaited_once_with(api.read, TOKEN_HASH, api.settings)


@pytest.mark.parametrize("renewed", [True, False])
def test_renew_session(api, renewed):
    api.renew.return_value = renewed
    response = request("POST", "/session/renew", token=TOKEN)

    api.renew.assert_awaited_once_with(api.write, TOKEN_HASH, api.settings)
    if renewed:
        assert_no_content(response)
    else:
        assert_error(response, 401, "UNAUTHORIZED")
    assert "set-cookie" not in response.headers


def test_login_to_logout_cookie_flow(api):
    """같은 클라이언트가 쿠키를 자동 저장하고 로그아웃 시 삭제하는지 확인한다."""
    async def run():
        async with client() as session:
            login = await session.post(PREFIX + "/login", json=CREDENTIALS)
            assert login.status_code == 200
            assert session.cookies.get(COOKIE) == TOKEN

            me = await session.get(PREFIX + "/me")
            assert me.status_code == 200
            assert me.json() == USER
            assert_no_content(await session.post(PREFIX + "/session/renew"))
            assert_no_content(await session.post(PREFIX + "/logout"))
            assert COOKIE not in session.cookies
            assert_error(await session.get(PREFIX + "/me"), 401, "UNAUTHORIZED")

    asyncio.run(run())
    api.lookup.assert_awaited_once_with(api.read, TOKEN_HASH, api.settings)
    api.renew.assert_awaited_once_with(api.write, TOKEN_HASH, api.settings)
    api.clear.assert_awaited_once_with(api.write, TOKEN_HASH)
