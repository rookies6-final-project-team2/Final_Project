from typing import Any, Annotated

from fastapi import Request, Depends

from app.security import hash_session_id
from app.query.auth import get_operator_by_session_hash
from app.api.errors import ApiError


async def get_current_user(request: Request) -> dict[str, Any]:
    setting = request.app.state.session_settings
    session_id = request.cookies.get(setting.cookie_name)
    if not session_id:
        raise ApiError(401, "UNAUTHORIZED", "로그인이 필요합니다.")
    session_id_hash = hash_session_id(session_id)
    async with request.app.state.engine.connect() as conn:
        user = await get_operator_by_session_hash(conn, session_id_hash, setting)
    if user is None:
        raise ApiError(401, "UNAUTHORIZED", "세션이 만료되었거나 유효하지 않습니다.")
    return user


async def require_operator(
    current_user: Annotated[dict[str, Any], Depends(get_current_user)]
) -> dict[str, Any]:
    if current_user["role"] != "OPERATOR":
        raise ApiError(403, "FORBIDDEN", "관제요원 권한이 필요합니다.")
    return current_user


async def require_responder(
    current_user: Annotated[dict[str, Any], Depends(get_current_user)]
) -> dict[str, Any]:
    if current_user["role"] != "RESPONDER":
        raise ApiError(403, "FORBIDDEN", "출동요원 권한이 필요합니다.")
    return current_user
