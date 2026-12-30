from typing import Any, Annotated
from asyncio import to_thread

from fastapi import APIRouter, Request, Response, Depends, status
from pydantic import BaseModel, field_validator, Field

from app.security import (
    verify_password,
    generate_session_id,
    hash_session_id,
    DUMMY_PASSWORD_HASH,
)
from app.query.auth import (
    get_operator_by_login_id,
    create_session,
    clear_session,
    renew_session as renew_session_db,
)
from app.api.dependencies import get_current_user
from app.api.errors import ApiError


router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class LoginRequest(BaseModel):
    login_id: str
    password: str = Field(min_length=1)

    @field_validator("login_id")
    @classmethod
    def validate_login_id(cls, login_id: str) -> str:
        login_id = login_id.strip()
        if not login_id:
            raise ValueError("아이디를 입력하세요")
        return login_id


class UserResponse(BaseModel):
    user_id: str
    name: str
    role: str


@router.post("/login", response_model=UserResponse)
async def login(
    request: Request, response: Response, body: LoginRequest
) -> UserResponse:
    setting = request.app.state.session_settings
    async with request.app.state.engine.connect() as conn:
        user = await get_operator_by_login_id(conn, body.login_id)
    stored_hash = user["password_hash"] if user is not None else None
    password_hash = stored_hash or DUMMY_PASSWORD_HASH
    password_valid = await to_thread(verify_password, body.password, password_hash)
    if user is None or not stored_hash or not password_valid:
        raise ApiError(401, "UNAUTHORIZED", "아이디 또는 비밀번호가 일치하지 않습니다.")

    session_id = generate_session_id()
    session_id_hash = hash_session_id(session_id)
    async with request.app.state.engine.begin() as conn:
        created = await create_session(conn, user["user_id"], session_id_hash, setting)
        if not created:
            raise ApiError(
                401, "UNAUTHORIZED", "아이디 또는 비밀번호가 일치하지 않습니다."
            )
    response.set_cookie(
        key=setting.cookie_name,
        value=session_id,
        httponly=True,
        secure=setting.cookie_secure,
        samesite=setting.cookie_samesite,
        path="/",
    )
    return UserResponse(user_id=user["user_id"], name=user["name"], role=user["role"])


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response) -> None:
    setting = request.app.state.session_settings
    session_id = request.cookies.get(setting.cookie_name)

    if session_id:
        session_id_hash = hash_session_id(session_id)
        async with request.app.state.engine.begin() as conn:
            await clear_session(conn, session_id_hash)
    response.delete_cookie(key=setting.cookie_name, path="/")


@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user: Annotated[dict[str, Any], Depends(get_current_user)]
) -> UserResponse:
    return UserResponse(
        user_id=current_user["user_id"],
        name=current_user["name"],
        role=current_user["role"],
    )


@router.post("/session/renew", status_code=status.HTTP_204_NO_CONTENT)
async def renew_session(request: Request) -> None:
    setting = request.app.state.session_settings
    session_id = request.cookies.get(setting.cookie_name)
    if not session_id:
        raise ApiError(401, "UNAUTHORIZED", "로그인이 필요합니다.")
    session_id_hash = hash_session_id(session_id)
    async with request.app.state.engine.begin() as conn:
        renewed = await renew_session_db(conn, session_id_hash, setting)
        if not renewed:
            raise ApiError(
                401, "UNAUTHORIZED", "세션이 만료되었거나 유효하지 않습니다."
            )
