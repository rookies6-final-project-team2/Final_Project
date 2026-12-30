import pytest

from app.config import SessionSettings


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for i in [
        "SESSION_IDLE_TIMEOUT_MS",
        "SESSION_ABSOLUTE_TIMEOUT_MS",
        "SESSION_COOKIE_NAME",
        "SESSION_COOKIE_SECURE",
        "SESSION_COOKIE_SAMESITE",
    ]:
        monkeypatch.delenv(i, raising=False)


def test_default_session_setting():
    settings = SessionSettings.from_env()
    assert settings.idle_timeout_ms == 1_800_000
    assert settings.absolute_timeout_ms == 28_800_000
    assert settings.cookie_name == "session_id"
    assert settings.cookie_secure is False
    assert settings.cookie_samesite == "lax"


def test_custom_session_settings(monkeypatch):
    monkeypatch.setenv("SESSION_IDLE_TIMEOUT_MS", "600000")
    monkeypatch.setenv("SESSION_ABSOLUTE_TIMEOUT_MS", "3600000")
    monkeypatch.setenv("SESSION_COOKIE_NAME", "test_session")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")
    monkeypatch.setenv("SESSION_COOKIE_SAMESITE", "strict")
    settings = SessionSettings.from_env()
    assert settings.idle_timeout_ms == 600000
    assert settings.absolute_timeout_ms == 3600000
    assert settings.cookie_name == "test_session"
    assert settings.cookie_secure is True
    assert settings.cookie_samesite == "strict"


@pytest.mark.parametrize("value", ["0", "-1", "-1000"])
def test_invalid_idle_timeout(monkeypatch, value):
    monkeypatch.setenv("SESSION_IDLE_TIMEOUT_MS", value)
    with pytest.raises(RuntimeError):
        SessionSettings.from_env()


@pytest.mark.parametrize(
    "env_name, value",
    [
        ("SESSION_IDLE_TIMEOUT_MS", "abc"),
        ("SESSION_IDLE_TIMEOUT_MS", "1.5"),
        ("SESSION_ABSOLUTE_TIMEOUT_MS", "abc"),
        ("SESSION_ABSOLUTE_TIMEOUT_MS", "1.5"),
    ],
)
def test_invalid_timeout_format(monkeypatch, env_name, value):
    monkeypatch.setenv(env_name, value)
    with pytest.raises(RuntimeError):
        SessionSettings.from_env()


def test_empty_timeout_uses_default(monkeypatch):
    monkeypatch.setenv("SESSION_IDLE_TIMEOUT_MS", "")
    monkeypatch.setenv("SESSION_ABSOLUTE_TIMEOUT_MS", "")
    settings = SessionSettings.from_env()
    assert settings.idle_timeout_ms == 1_800_000
    assert settings.absolute_timeout_ms == 28_800_000


def test_absolute_timeout_less_than_idle(monkeypatch):
    monkeypatch.setenv("SESSION_IDLE_TIMEOUT_MS", "1800000")
    monkeypatch.setenv("SESSION_ABSOLUTE_TIMEOUT_MS", "600000")
    with pytest.raises(RuntimeError):
        SessionSettings.from_env()


def test_absolute_timeout_equal_to_idle(monkeypatch):
    monkeypatch.setenv("SESSION_IDLE_TIMEOUT_MS", "1800000")
    monkeypatch.setenv("SESSION_ABSOLUTE_TIMEOUT_MS", "1800000")
    settings = SessionSettings.from_env()
    assert settings.idle_timeout_ms == 1_800_000
    assert settings.absolute_timeout_ms == 1_800_000


@pytest.mark.parametrize("value", ["", " ", "  "])
def test_invalid_cookie_name(monkeypatch, value):
    monkeypatch.setenv("SESSION_COOKIE_NAME", value)
    with pytest.raises(RuntimeError):
        SessionSettings.from_env()


def test_cookie_name_strip(monkeypatch):
    monkeypatch.setenv("SESSION_COOKIE_NAME", " test_session ")
    settings = SessionSettings.from_env()
    assert settings.cookie_name == "test_session"


@pytest.mark.parametrize(
    "value,expected",
    [
        ("true", True),
        ("false", False),
        ("TRUE", True),
        ("FALSE", False),
        (" True ", True),
        (" False ", False),
    ],
)
def test_cookie_secure_valid(monkeypatch, value, expected):
    monkeypatch.setenv("SESSION_COOKIE_SECURE", value)
    settings = SessionSettings.from_env()
    assert settings.cookie_secure is expected


@pytest.mark.parametrize("value", ["1", "0", "yes", "no", "", "abc"])
def test_cookie_secure_invalid(monkeypatch, value):
    monkeypatch.setenv("SESSION_COOKIE_SECURE", value)
    with pytest.raises(RuntimeError):
        SessionSettings.from_env()


@pytest.mark.parametrize(
    "value, expected",
    [
        ("strict", "strict"),
        ("lax", "lax"),
        ("none", "none"),
        ("STRICT", "strict"),
        ("LAX", "lax"),
        (" NONE ", "none"),
    ],
)
def test_cookie_samesite_valid(monkeypatch, value, expected):
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")
    monkeypatch.setenv("SESSION_COOKIE_SAMESITE", value)
    settings = SessionSettings.from_env()
    assert settings.cookie_samesite == expected


@pytest.mark.parametrize("value", ["invalid", "true", "false", "abc"])
def test_cookie_samesite_invalid(monkeypatch, value):
    monkeypatch.setenv("SESSION_COOKIE_SAMESITE", value)
    with pytest.raises(RuntimeError):
        SessionSettings.from_env()


@pytest.mark.parametrize("value", ["", " ", "  "])
def test_empty_cookie_samesite_uses_default(monkeypatch, value):
    monkeypatch.setenv("SESSION_COOKIE_SAMESITE", value)
    settings = SessionSettings.from_env()
    assert settings.cookie_samesite == "lax"


def test_samesite_none_requires_secure(monkeypatch):
    monkeypatch.setenv("SESSION_COOKIE_SAMESITE", "none")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")
    with pytest.raises(RuntimeError):
        SessionSettings.from_env()
