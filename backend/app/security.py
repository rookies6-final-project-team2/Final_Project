import hashlib
import secrets
import string

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHash
from argon2.exceptions import VerificationError


password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if not password_hash:
        return False
    try:
        return password_hasher.verify(password_hash, password)
    except (VerificationError, InvalidHash):
        return False


def generate_session_id() -> str:
    return secrets.token_urlsafe(32)


def hash_session_id(session_id: str) -> str:

    return hashlib.sha256(session_id.encode("utf-8")).hexdigest()


def generate_password(length: int = 16) -> str:
    if length < 16:
        raise ValueError("비밀번호 길이가 맞지 않습니다.")
    characters = string.ascii_letters + string.digits
    return "".join(secrets.choice(characters) for _ in range(length))


# 미등록 계정 및 비밀번호 해시 미존재 시에도 Argon2 검증을 수행하여 응답 시간 차이를 줄임
DUMMY_PASSWORD_HASH = hash_password(generate_password())
