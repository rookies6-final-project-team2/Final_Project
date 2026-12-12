"""목록 커서 (API 설계서 v0.7 보완 2.3: 정렬값과 식별자를 함께 쓰는 불투명 문자열).

base64url(JSON {"v": 1, "s": 정렬, "k": [정렬값..., event_id]}), 끝의 = 패딩은 뗀다.
클라이언트는 내용을 해석하지 않고 next_cursor를 그대로 다시 보낸다.
"""

import base64
import binascii
import json
import uuid
from typing import Any

from app.api.errors import invalid_parameter

VERSION = 1


def encode_cursor(sort: str, keys: list[Any]) -> str:
    raw = json.dumps({"v": VERSION, "s": sort, "k": keys}, separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(cursor: str, sort: str, types: tuple[type, ...]) -> list[Any]:
    """커서를 풀어 정렬값 목록(마지막은 uuid.UUID)을 돌려준다. 맞지 않으면 400."""
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()).decode())
        keys = data["k"]
        ok = (
            isinstance(data, dict)
            and data.get("v") == VERSION
            and isinstance(keys, list)
            and len(keys) == len(types) + 1
        )
    except (ValueError, KeyError, TypeError, binascii.Error, UnicodeDecodeError):
        ok = False
    if not ok:
        raise invalid_parameter("cursor 값이 올바르지 않습니다.")
    if data.get("s") != sort:
        raise invalid_parameter("cursor가 다른 정렬(sort)에서 만든 값입니다. 같은 쿼리로 다시 요청하세요.")
    values = keys[:-1]
    for value, t in zip(values, types):
        # bool은 int의 하위 타입이라 따로 막는다
        if not isinstance(value, t) or isinstance(value, bool):
            raise invalid_parameter("cursor 값이 올바르지 않습니다.")
    try:
        event_id = uuid.UUID(str(keys[-1]))
    except ValueError:
        raise invalid_parameter("cursor 값이 올바르지 않습니다.") from None
    return [*values, event_id]
