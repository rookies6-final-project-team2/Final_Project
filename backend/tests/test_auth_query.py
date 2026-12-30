"""인증 쿼리를 테스트별 메모리 SQLite에서 검증한다. 외부 DB는 사용하지 않는다."""

import asyncio
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.config import SessionSettings
from app.db.models import Operator
from app.query import auth


NOW = 1_800_000_000_000
IDLE = 30 * 60 * 1000
ABSOLUTE = 8 * 60 * 60 * 1000
SESSION_HASH = "a" * 64
OTHER_HASH = "b" * 64
OPERATORS = Operator.__table__


@pytest.fixture
def settings(monkeypatch):
    monkeypatch.setattr(auth, "now_ms", lambda: NOW)
    return SessionSettings(
        idle_timeout_ms=IDLE,
        absolute_timeout_ms=ABSOLUTE,
        cookie_name="session_id",
        cookie_secure=False,
        cookie_samesite="lax",
    )


@pytest.fixture
def db():
    """PostgreSQL의 LEAST를 등록하고 두 계정을 독립된 DB에 준비한다."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    try:
        with engine.connect() as connection:
            connection.connection.driver_connection.create_function("least", 2, min)
            OPERATORS.create(connection)
            connection.execute(
                OPERATORS.insert(),
                [
                    {
                        "user_id": "u1",
                        "login_id": "operator001",
                        "password_hash": "test-password-hash",
                        "name": "김관제",
                        "role": "OPERATOR",
                        "session_id_hash": SESSION_HASH,
                        "session_created_at": NOW - 60_000,
                        "session_expires_at": NOW + IDLE - 60_000,
                    },
                    {
                        "user_id": "u2",
                        "login_id": "responder001",
                        "password_hash": None,
                        "name": "이출동",
                        "role": "RESPONDER",
                        "session_id_hash": OTHER_HASH,
                        "session_created_at": NOW - 30_000,
                        "session_expires_at": NOW + IDLE - 30_000,
                    },
                ],
            )
            yield connection
    finally:
        engine.dispose()


@pytest.fixture
def conn(db):
    """비동기 execute 호출을 테스트용 동기 연결에 전달한다."""
    connection = AsyncMock(spec=AsyncConnection)
    connection.execute.side_effect = db.execute
    return connection


def read_operator(db, user_id="u1"):
    stmt = select(OPERATORS).where(OPERATORS.c.user_id == user_id)
    return dict(db.execute(stmt).mappings().one())


def set_times(db, created_at, expires_at):
    db.execute(
        OPERATORS.update()
        .where(OPERATORS.c.user_id == "u1")
        .values(session_created_at=created_at, session_expires_at=expires_at)
    )


@pytest.mark.parametrize(
    "login_id, user_id, name, role, password_hash",
    [
        ("operator001", "u1", "김관제", "OPERATOR", "test-password-hash"),
        ("responder001", "u2", "이출동", "RESPONDER", None),
    ],
)
def test_get_operator_by_login_id(conn, login_id, user_id, name, role, password_hash):
    user = asyncio.run(auth.get_operator_by_login_id(conn, login_id))

    assert isinstance(user, dict)
    assert user == {
        "user_id": user_id,
        "login_id": login_id,
        "name": name,
        "role": role,
        "password_hash": password_hash,
    }


def test_get_operator_by_login_id_missing(conn):
    assert asyncio.run(auth.get_operator_by_login_id(conn, "unknown")) is None


def test_create_session_replaces_previous_session(db, conn, settings):
    before = read_operator(db)
    other = read_operator(db, "u2")
    new_hash = "c" * 64

    created = asyncio.run(auth.create_session(conn, "u1", new_hash, settings))

    assert created is True
    assert read_operator(db) == {
        **before,
        "session_id_hash": new_hash,
        "session_created_at": NOW,
        "session_expires_at": NOW + IDLE,
    }
    assert read_operator(db, "u2") == other
    assert asyncio.run(auth.get_operator_by_session_hash(conn, SESSION_HASH, settings)) is None


def test_create_session_missing_user(db, conn, settings):
    before = read_operator(db)
    assert asyncio.run(auth.create_session(conn, "missing", "c" * 64, settings)) is False
    assert read_operator(db) == before


@pytest.mark.parametrize(
    "session_hash, expected",
    [
        (SESSION_HASH, {"user_id": "u1", "name": "김관제", "role": "OPERATOR"}),
        (OTHER_HASH, {"user_id": "u2", "name": "이출동", "role": "RESPONDER"}),
    ],
)
def test_get_operator_by_session_hash(conn, settings, session_hash, expected):
    user = asyncio.run(auth.get_operator_by_session_hash(conn, session_hash, settings))
    assert isinstance(user, dict)
    assert user == expected


# 한 조건만 만료시켜 유휴 만료와 최대 수명 검사를 각각 검증한다.
INVALID_SESSIONS = [
    pytest.param("unknown", NOW - 1, NOW + IDLE, id="unknown-hash"),
    pytest.param(SESSION_HASH, NOW - IDLE, NOW, id="idle-boundary"),
    pytest.param(SESSION_HASH, NOW - IDLE - 1, NOW - 1, id="idle-expired"),
    pytest.param(SESSION_HASH, NOW - ABSOLUTE, NOW + 1, id="absolute-boundary"),
    pytest.param(SESSION_HASH, NOW - ABSOLUTE - 1, NOW + 1, id="absolute-expired"),
    pytest.param(SESSION_HASH, None, NOW + IDLE, id="missing-created-at"),
    pytest.param(SESSION_HASH, NOW - 1, None, id="missing-expires-at"),
]


@pytest.mark.parametrize("session_hash, created_at, expires_at", INVALID_SESSIONS)
def test_get_operator_by_session_hash_invalid(
    db, conn, settings, session_hash, created_at, expires_at
):
    set_times(db, created_at, expires_at)
    user = asyncio.run(auth.get_operator_by_session_hash(conn, session_hash, settings))
    assert user is None


def test_clear_session_only_clears_matching_session(db, conn):
    before = read_operator(db)
    other = read_operator(db, "u2")

    assert asyncio.run(auth.clear_session(conn, SESSION_HASH)) is True
    assert read_operator(db) == {
        **before,
        "session_id_hash": None,
        "session_created_at": None,
        "session_expires_at": None,
    }
    assert read_operator(db, "u2") == other
    assert asyncio.run(auth.clear_session(conn, SESSION_HASH)) is False


def test_clear_session_unknown_hash(db, conn):
    before = read_operator(db)
    assert asyncio.run(auth.clear_session(conn, "unknown")) is False
    assert read_operator(db) == before


@pytest.mark.parametrize(
    "created_at, expected_expiry",
    [
        pytest.param(NOW - IDLE + 1, NOW + IDLE, id="extend-idle"),
        pytest.param(NOW - ABSOLUTE + 60_000, NOW + 60_000, id="cap-at-absolute"),
        pytest.param(NOW - ABSOLUTE + 1, NOW + 1, id="last-valid-ms"),
    ],
)
def test_renew_session_only_updates_expiry(db, conn, settings, created_at, expected_expiry):
    set_times(db, created_at, NOW + 1)
    before = read_operator(db)
    other = read_operator(db, "u2")

    assert asyncio.run(auth.renew_session(conn, SESSION_HASH, settings)) is True
    assert read_operator(db) == {**before, "session_expires_at": expected_expiry}
    assert read_operator(db, "u2") == other


@pytest.mark.parametrize("session_hash, created_at, expires_at", INVALID_SESSIONS)
def test_renew_session_rejects_invalid(
    db, conn, settings, session_hash, created_at, expires_at
):
    set_times(db, created_at, expires_at)
    before = read_operator(db)

    assert asyncio.run(auth.renew_session(conn, session_hash, settings)) is False
    assert read_operator(db) == before


def test_session_lifecycle(db, conn, settings):
    """로그아웃한 계정의 재로그인과 이전 세션의 무효화를 확인한다."""
    assert asyncio.run(auth.clear_session(conn, SESSION_HASH)) is True
    new_hash = "d" * 64
    assert asyncio.run(auth.create_session(conn, "u1", new_hash, settings)) is True
    assert asyncio.run(auth.clear_session(conn, SESSION_HASH)) is False
    user = asyncio.run(auth.get_operator_by_session_hash(conn, new_hash, settings))
    assert user["user_id"] == "u1"

    assert asyncio.run(auth.clear_session(conn, new_hash)) is True
    assert asyncio.run(auth.get_operator_by_session_hash(conn, new_hash, settings)) is None
    assert asyncio.run(auth.renew_session(conn, new_hash, settings)) is False
    assert read_operator(db)["session_id_hash"] is None
