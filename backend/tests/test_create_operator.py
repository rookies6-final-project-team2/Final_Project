"""실제 사용자 입력과 DB 연결 없이 계정 생성 CLI를 검증한다."""

import asyncio
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

import app.db.create_operator as operator_cli


@pytest.fixture
def mock_input(monkeypatch):
    """입력값을 모두 소비한 뒤 재입력하면 즉시 실패하도록 한다."""
    prompt = MagicMock(side_effect=[])
    monkeypatch.setattr("builtins.input", prompt)
    return prompt


@pytest.mark.parametrize("name", ["홍길동", "가" * 50])
def test_input_operator_info_valid(mock_input, name):
    mock_input.side_effect = [name]
    assert operator_cli.input_operator_info() == name
    mock_input.assert_called_once()


def test_input_operator_info_strip(mock_input):
    mock_input.side_effect = ["  홍길동  "]
    assert operator_cli.input_operator_info() == "홍길동"


@pytest.mark.parametrize("empty", ["", "   "])
def test_input_operator_info_empty(mock_input, empty):
    mock_input.side_effect = [empty, "홍길동"]
    assert operator_cli.input_operator_info() == "홍길동"
    assert mock_input.call_count == 2


def test_input_operator_info_too_long(mock_input):
    mock_input.side_effect = ["가" * 51, "홍길동"]
    assert operator_cli.input_operator_info() == "홍길동"
    assert mock_input.call_count == 2


def test_input_operator_info_only_digits(mock_input):
    mock_input.side_effect = ["12345", "홍길동"]
    assert operator_cli.input_operator_info() == "홍길동"
    assert mock_input.call_count == 2


def test_select_role_operator(mock_input):
    mock_input.side_effect = ["1"]
    assert operator_cli.select_role() == "OPERATOR"


def test_select_role_responder(mock_input):
    mock_input.side_effect = [" 2 "]
    assert operator_cli.select_role() == "RESPONDER"


@pytest.mark.parametrize("invalid", ["3", "", "abc"])
def test_select_role_invalid(mock_input, invalid):
    mock_input.side_effect = [invalid, "1"]
    assert operator_cli.select_role() == "OPERATOR"
    assert mock_input.call_count == 2


@pytest.fixture
def conn():
    """execute는 비동기이고 반환된 결과 객체의 조회 메서드는 동기다."""
    connection = AsyncMock(spec=AsyncConnection)
    connection.execute.return_value = MagicMock()
    return connection


def generate_id(conn, role, existing_ids):
    conn.execute.return_value.scalars.return_value.all.return_value = existing_ids
    login_id = asyncio.run(operator_cli.generate_login_id(conn, role))
    conn.execute.assert_awaited_once()
    return login_id


def test_generate_login_id_first_operator(conn):
    assert generate_id(conn, "OPERATOR", []) == "operator001"


def test_generate_login_id_first_responder(conn):
    assert generate_id(conn, "RESPONDER", []) == "responder001"


@pytest.mark.parametrize(
    "role, existing_ids, expected",
    [
        ("OPERATOR", ["operator001", "operator002"], "operator003"),
        ("RESPONDER", ["responder009"], "responder010"),
        ("OPERATOR", ["operator999"], "operator1000"),
    ],
)
def test_generate_login_id_increment(conn, role, existing_ids, expected):
    assert generate_id(conn, role, existing_ids) == expected


def test_generate_login_id_gap(conn):
    existing_ids = ["operator005", "operator001"]
    assert generate_id(conn, "OPERATOR", existing_ids) == "operator006"


def test_generate_login_id_ignore_invalid(conn):
    existing_ids = ["operator", "operatorABC", "operator001", "operator99x"]
    assert generate_id(conn, "OPERATOR", existing_ids) == "operator002"


def test_generate_login_id_invalid_role(conn):
    with pytest.raises(ValueError, match="유효하지 않은 사용자 역할"):
        asyncio.run(operator_cli.generate_login_id(conn, "UNKNOWN"))
    conn.execute.assert_not_awaited()


@pytest.fixture
def mock_account(monkeypatch):
    """계정 생성 테스트에서 아이디 조회와 암호 해싱을 분리한다."""
    generate = AsyncMock(return_value="operator001")
    hash_password = MagicMock(return_value="test-hash")
    monkeypatch.setattr(operator_cli, "generate_login_id", generate)
    monkeypatch.setattr(operator_cli, "hash_password", hash_password)
    return generate, hash_password


def test_create_operator_success(conn, mock_account):
    generate, _ = mock_account
    conn.execute.return_value.scalar_one_or_none.return_value = "operator001"

    login_id = asyncio.run(
        operator_cli.create_operator(conn, "홍길동", "OPERATOR", "test-password")
    )

    assert login_id == "operator001"
    generate.assert_awaited_once_with(conn, "OPERATOR")
    conn.execute.assert_awaited_once()
    params = conn.execute.await_args.args[0].compile().params
    assert UUID(params["user_id"]).version == 4
    assert params["name"] == "홍길동"
    assert params["role"] == "OPERATOR"
    assert params["login_id"] == login_id


def test_create_operator_password_hash(conn, mock_account):
    _, hash_password = mock_account
    conn.execute.return_value.scalar_one_or_none.return_value = "operator001"
    password = "test-password"

    asyncio.run(operator_cli.create_operator(conn, "홍길동", "OPERATOR", password))

    hash_password.assert_called_once_with(password)
    params = conn.execute.await_args.args[0].compile().params
    assert params["password_hash"] == hash_password.return_value
    assert password not in params.values()


def test_create_operator_retry(conn, mock_account):
    generate, hash_password = mock_account
    generate.side_effect = ["operator001", "operator002"]
    conn.execute.return_value.scalar_one_or_none.side_effect = [None, "operator002"]

    login_id = asyncio.run(
        operator_cli.create_operator(conn, "홍길동", "OPERATOR", "test-password")
    )

    assert login_id == "operator002"
    assert generate.await_count == 2
    assert conn.execute.await_count == 2
    attempts = [call.args[0].compile().params for call in conn.execute.await_args_list]
    assert [params["login_id"] for params in attempts] == ["operator001", "operator002"]
    assert attempts[0]["user_id"] == attempts[1]["user_id"]
    hash_password.assert_called_once_with("test-password")


def test_create_operator_max_retry(conn, mock_account):
    generate, _ = mock_account
    conn.execute.return_value.scalar_one_or_none.return_value = None

    with pytest.raises(RuntimeError, match="최대 시도 횟수"):
        asyncio.run(
            operator_cli.create_operator(conn, "홍길동", "OPERATOR", "test-password")
        )

    assert generate.await_count == 10
    assert conn.execute.await_count == 10


@pytest.fixture
def cli(monkeypatch, conn):
    """실제 환경변수, 엔진, 계정 생성 함수를 사용하지 않는다."""
    engine = MagicMock(spec=AsyncEngine)
    engine.begin.return_value.__aenter__.return_value = conn
    create = AsyncMock(return_value="responder001")
    monkeypatch.setattr(operator_cli, "input_operator_info", lambda: "홍길동")
    monkeypatch.setattr(operator_cli, "select_role", lambda: "RESPONDER")
    monkeypatch.setattr(operator_cli, "generate_password", lambda: "cli-test-password")
    monkeypatch.setattr(operator_cli, "database_url", lambda: "test-url")
    monkeypatch.setattr(operator_cli, "create_async_engine", lambda url: engine)
    monkeypatch.setattr(operator_cli, "create_operator", create)
    return engine, create


def test_main_success(cli, conn, capsys):
    engine, create = cli
    asyncio.run(operator_cli.main())

    create.assert_awaited_once_with(conn, "홍길동", "RESPONDER", "cli-test-password")
    engine.begin.assert_called_once_with()
    engine.dispose.assert_awaited_once_with()
    output = capsys.readouterr().out
    assert "계정 생성 완료" in output
    assert "사용자 이름: 홍길동" in output
    assert "사용자 역할: RESPONDER" in output
    assert "로그인 아이디: responder001" in output
    assert output.count("cli-test-password") == 1


def test_main_failure(cli, capsys):
    engine, create = cli
    create.side_effect = RuntimeError("계정 생성 실패")

    with pytest.raises(RuntimeError, match="계정 생성 실패"):
        asyncio.run(operator_cli.main())

    engine.dispose.assert_awaited_once_with()
    captured = capsys.readouterr()
    assert "계정 생성 완료" not in captured.out
    assert "cli-test-password" not in captured.out + captured.err
