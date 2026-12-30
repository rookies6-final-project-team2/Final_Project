import hashlib
import string

import pytest
from argon2.exceptions import VerifyMismatchError

from app.security import (
    DUMMY_PASSWORD_HASH,
    generate_password,
    generate_session_id,
    hash_password,
    hash_session_id,
    password_hasher,
    verify_password,
)


def test_hash_password_returns_string():
    password = "asdfddfdf444"
    password_hash = hash_password(password)
    assert isinstance(password_hash, str)
    assert password_hash != ""


def test_hash_password_not_plaintext():
    password = "asdfddfdf444"
    password_hash = hash_password(password)
    assert password != password_hash


def test_hash_password_uses_argon2():
    password = "asdfddfdf444"
    password_hash = hash_password(password)
    assert password_hash.startswith("$argon2")


def test_hash_password_different_salt():
    password = "asdfddfdf444"
    password_hash1 = hash_password(password)
    password_hash2 = hash_password(password)
    assert password_hash1 != password_hash2


def test_verify_password_success():
    password = "asdfddfdf444"
    password_hash = hash_password(password)
    result = verify_password(password, password_hash)
    assert result is True


def test_verify_password_failure():
    password = "asdfddfdf444"
    wrong_password = "asdfddfdf44455"
    password_hash = hash_password(password)
    result = verify_password(wrong_password, password_hash)
    assert result is False


def test_verify_password_none_hash():
    password = "asdfddfdf444"
    result = verify_password(password, None)
    assert result is False


def test_verify_password_empty_hash():
    password = "asdfddfdf444"
    result = verify_password(password, "")
    assert result is False


def test_verify_password_invalid_hash():
    password = "asdfddfdf444"
    invalid_hash = "ddd45f45d"
    result = verify_password(password, invalid_hash)
    assert result is False


def test_dummy_password_hash_format():
    assert isinstance(DUMMY_PASSWORD_HASH, str)
    assert DUMMY_PASSWORD_HASH.startswith("$argon2")
    assert password_hasher.check_needs_rehash(DUMMY_PASSWORD_HASH) is False


def test_dummy_password_hash_verification():
    password = "not-the-dummy-password!"
    with pytest.raises(VerifyMismatchError):
        password_hasher.verify(DUMMY_PASSWORD_HASH, password)
    assert verify_password(password, DUMMY_PASSWORD_HASH) is False


def test_generate_session_id_returns_string():
    session_id = generate_session_id()
    assert isinstance(session_id, str)
    assert session_id != ""


def test_generate_session_id_length():
    session_id = generate_session_id()
    assert len(session_id) == 43


def test_generate_session_id_unique():
    session_id1 = generate_session_id()
    session_id2 = generate_session_id()
    assert session_id1 != session_id2


def test_generate_session_id_url_safe():
    session_id = generate_session_id()
    allowed_characters = string.ascii_letters + string.digits + "-" + "_"
    assert all(char in allowed_characters for char in session_id)


def test_hash_session_id_length():
    session_id = generate_session_id()
    session_id_hash = hash_session_id(session_id)
    assert isinstance(session_id_hash, str)
    assert len(session_id_hash) == 64


def test_hash_session_id_not_plaintext():
    session_id = generate_session_id()
    session_id_hash = hash_session_id(session_id)
    assert session_id != session_id_hash


def test_hash_session_id_consistency():
    session_id = generate_session_id()
    session_id_hash1 = hash_session_id(session_id)
    session_id_hash2 = hash_session_id(session_id)
    assert session_id_hash1 == session_id_hash2


def test_hash_session_id_different_input():
    session_id1 = generate_session_id()
    session_id2 = generate_session_id()
    session_id_hash1 = hash_session_id(session_id1)
    session_id_hash2 = hash_session_id(session_id2)
    assert session_id_hash1 != session_id_hash2


def test_hash_session_id_sha256():
    session_id = "dfdfdf"
    expected_hash = hashlib.sha256(session_id.encode("utf-8")).hexdigest()
    session_id_hash = hash_session_id(session_id)
    assert session_id_hash == expected_hash


def test_generate_password_default_length():
    password = generate_password()
    assert isinstance(password, str)
    assert len(password) == 16


@pytest.mark.parametrize("length", [16, 20, 32, 64])
def test_generate_password_custom_length(length):
    password = generate_password(length)
    assert len(password) == length


@pytest.mark.parametrize("length", [-1, 0, 8, 15])
def test_generate_password_invalid_length(length):
    with pytest.raises(ValueError):
        generate_password(length)


def test_generate_password_characters():
    password = generate_password()
    allowed_characters = string.ascii_letters + string.digits
    assert all(char in allowed_characters for char in password)


def test_generate_password_randomness():
    password1 = generate_password()
    password2 = generate_password()
    assert password1 != password2
