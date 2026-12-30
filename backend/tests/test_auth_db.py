"""인증 API와 PostgreSQL 통합 테스트. 0002 이상으로 마이그레이션된 DB가 필요하다.

기존 계정 데이터는 복사하지 않는다. 동일 연결의 임시 테이블에서만 실행하고
테스트 종료 시 외부 트랜잭션을 롤백한다. MQTT와 실제 HTTP 서버는 사용하지 않는다.
"""

import asyncio
import os
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import SessionSettings
from app.db.create_operator import create_operator
from app.db.models import Operator
from app.main import app
from app.query import auth
from app.security import generate_password, hash_session_id, verify_password


pytestmark = pytest.mark.skipif(
    not os.environ.get("DATABASE_URL"), reason="DATABASE_URL 없음"
)

PREFIX = "/api/v1/auth"
START = 1_800_000_000_000
IDLE = 1_800_000
ABSOLUTE = 28_800_000
COOKIE = "test_session"
SETTINGS = SessionSettings(
    idle_timeout_ms=IDLE,
    absolute_timeout_ms=ABSOLUTE,
    cookie_name=COOKIE,
    cookie_secure=True,
    cookie_samesite="lax",
)


class ConnectionScope:
    """라우터의 읽기와 쓰기를 임시 테이블이 있는 하나의 연결에 묶는다."""

    def __init__(self, conn):
        self.conn = conn

    @asynccontextmanager
    async def connect(self):
        yield self.conn

    @asynccontextmanager
    async def begin(self):
        # 라우터의 트랜잭션 종료가 외부 트랜잭션을 커밋하지 않도록 한다.
        async with self.conn.begin_nested():
            yield self.conn


def client():
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="https://test.example",
    )


@asynccontextmanager
async def auth_db(monkeypatch):
    engine = create_async_engine(os.environ["DATABASE_URL"])
    clock = SimpleNamespace(now=START)
    try:
        async with engine.connect() as conn:
            transaction = await conn.begin()
            try:
                await conn.exec_driver_sql(
                    "CREATE TEMP TABLE operators "
                    "(LIKE public.operators INCLUDING ALL) ON COMMIT DROP"
                )
                # 이름 해석을 임시 스키마로 제한한다. 원본 테이블로 대체되지 않는다.
                await conn.exec_driver_sql("SET LOCAL search_path TO pg_temp, pg_catalog")
                monkeypatch.setattr(app.state, "engine", ConnectionScope(conn), raising=False)
                monkeypatch.setattr(app.state, "session_settings", SETTINGS, raising=False)
                monkeypatch.setattr(auth, "now_ms", lambda: clock.now)
                async with client() as http:
                    yield conn, http, clock
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


async def account(conn, role="OPERATOR"):
    password = generate_password()
    login_id = await create_operator(conn, "테스트요원", role, password)
    return {"login_id": login_id, "password": password}


async def read_user(conn, credentials):
    stmt = select(Operator.__table__).where(Operator.login_id == credentials["login_id"])
    return dict((await conn.execute(stmt)).mappings().one())


async def login(http, credentials):
    response = await http.post(PREFIX + "/login", json=credentials)
    assert response.status_code == 200
    assert http.cookies.get(COOKIE)
    return response.json()


def assert_unauthorized(response):
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def assert_no_content(response):
    assert response.status_code == 204
    assert response.content == b""


@pytest.mark.parametrize(
    "role, expected_id", [("OPERATOR", "operator001"), ("RESPONDER", "responder001")]
)
def test_account_login_renew_logout(monkeypatch, role, expected_id):
    async def run():
        async with auth_db(monkeypatch) as (conn, http, clock):
            credentials = await account(conn, role)
            assert credentials["login_id"] == expected_id
            original = await read_user(conn, credentials)
            assert verify_password(credentials["password"], original["password_hash"])
            assert original["session_id_hash"] is None
            assert original["session_created_at"] is None
            assert original["session_expires_at"] is None

            user = await login(http, credentials)
            assert user == {"user_id": original["user_id"], "name": "테스트요원", "role": role}
            token = http.cookies[COOKIE]
            saved = await read_user(conn, credentials)
            assert saved == {
                **original,
                "session_id_hash": hash_session_id(token),
                "session_created_at": START,
                "session_expires_at": START + IDLE,
            }

            clock.now += 300_000
            me = await http.get(PREFIX + "/me")
            assert me.status_code == 200
            assert me.json() == user
            assert await read_user(conn, credentials) == saved

            assert_no_content(await http.post(PREFIX + "/session/renew"))
            assert await read_user(conn, credentials) == {
                **saved,
                "session_expires_at": clock.now + IDLE,
            }

            assert_no_content(await http.post(PREFIX + "/logout"))
            assert COOKIE not in http.cookies
            assert await read_user(conn, credentials) == original
            assert_unauthorized(await http.get(PREFIX + "/me"))
            assert_no_content(await http.post(PREFIX + "/logout"))

            # 쿠키를 다시 보내도 서버에서 폐기한 세션은 복구되지 않는다.
            http.cookies.set(COOKIE, token)
            assert_unauthorized(await http.get(PREFIX + "/me"))
            assert_unauthorized(await http.post(PREFIX + "/session/renew"))

    asyncio.run(run())


@pytest.mark.parametrize("reason", ["unknown-login", "wrong-password", "missing-hash"])
def test_failed_login_does_not_create_session(monkeypatch, reason):
    async def run():
        async with auth_db(monkeypatch) as (conn, http, _):
            credentials = await account(conn)
            body = credentials.copy()
            if reason == "unknown-login":
                body["login_id"] = "missing"
            elif reason == "wrong-password":
                body["password"] += "x"
            else:
                await conn.execute(
                    update(Operator)
                    .where(Operator.login_id == credentials["login_id"])
                    .values(password_hash=None)
                )
            before = await read_user(conn, credentials)
            response = await http.post(PREFIX + "/login", json=body)
            assert_unauthorized(response)
            assert COOKIE not in http.cookies
            assert await read_user(conn, credentials) == before

    asyncio.run(run())


def test_relogin_invalidates_old_session(monkeypatch):
    async def run():
        async with auth_db(monkeypatch) as (conn, old, clock):
            credentials = await account(conn)
            await login(old, credentials)
            clock.now += 1_000
            async with client() as new:
                user = await login(new, credentials)
                assert old.cookies[COOKIE] != new.cookies[COOKIE]
                current = await read_user(conn, credentials)
                assert current["session_created_at"] == clock.now
                assert current["session_id_hash"] == hash_session_id(new.cookies[COOKIE])
                assert_unauthorized(await old.get(PREFIX + "/me"))
                assert_unauthorized(await old.post(PREFIX + "/session/renew"))
                assert_no_content(await old.post(PREFIX + "/logout"))
                assert await read_user(conn, credentials) == current
                assert (await new.get(PREFIX + "/me")).json() == user

    asyncio.run(run())


@pytest.mark.parametrize(
    "limit, offset",
    [
        ("idle", -1),
        ("idle", 0),
        ("idle", 1),
        ("absolute", -1),
        ("absolute", 0),
        ("absolute", 1),
    ],
)
def test_session_expiry_boundaries(monkeypatch, limit, offset):
    async def run():
        async with auth_db(monkeypatch) as (conn, http, clock):
            credentials = await account(conn)
            await login(http, credentials)
            if limit == "absolute":
                # 유휴 만료 조건은 통과시키고 최대 수명 검사만 분리한다.
                await conn.execute(
                    update(Operator)
                    .where(Operator.login_id == credentials["login_id"])
                    .values(session_expires_at=START + ABSOLUTE + IDLE)
                )
                clock.now = START + ABSOLUTE + offset
            else:
                clock.now = START + IDLE + offset

            before = await read_user(conn, credentials)
            me = await http.get(PREFIX + "/me")
            renew = await http.post(PREFIX + "/session/renew")
            after = await read_user(conn, credentials)
            if offset < 0:
                assert me.status_code == 200
                assert_no_content(renew)
                expected = min(clock.now + IDLE, START + ABSOLUTE)
                assert after == {**before, "session_expires_at": expected}
            else:
                assert_unauthorized(me)
                assert_unauthorized(renew)
                assert after == before

    asyncio.run(run())


def test_renewal_capped_at_absolute_expiry(monkeypatch):
    async def run():
        async with auth_db(monkeypatch) as (conn, http, clock):
            credentials = await account(conn)
            await login(http, credentials)
            # 실제 대기 없이 유휴 만료 전에 반복 갱신한다.
            while clock.now + IDLE < START + ABSOLUTE:
                clock.now += IDLE - 1
                assert_no_content(await http.post(PREFIX + "/session/renew"))
            row = await read_user(conn, credentials)
            assert row["session_created_at"] == START
            assert row["session_expires_at"] == START + ABSOLUTE
            clock.now = START + ABSOLUTE
            assert_unauthorized(await http.post(PREFIX + "/session/renew"))

    asyncio.run(run())


def test_logout_does_not_clear_another_account(monkeypatch):
    async def run():
        async with auth_db(monkeypatch) as (conn, first, _):
            operator = await account(conn)
            responder = await account(conn, "RESPONDER")
            await login(first, operator)
            async with client() as second:
                user = await login(second, responder)
                before = await read_user(conn, responder)
                assert_no_content(await first.post(PREFIX + "/logout"))
                assert await read_user(conn, responder) == before
                assert (await second.get(PREFIX + "/me")).json() == user

    asyncio.run(run())


def test_session_hash_unique_constraint(monkeypatch):
    async def run():
        async with auth_db(monkeypatch) as (conn, http, _):
            first = await account(conn)
            second = await account(conn)
            assert second["login_id"] == "operator002"
            await login(http, first)
            other = await read_user(conn, second)
            duplicate = hash_session_id(http.cookies[COOKIE])
            with pytest.raises(IntegrityError) as exc:
                async with conn.begin_nested():
                    await auth.create_session(conn, other["user_id"], duplicate, SETTINGS)
            assert exc.value.orig.sqlstate == "23505"
            assert await read_user(conn, second) == other
            assert (await http.get(PREFIX + "/me")).status_code == 200

    asyncio.run(run())
