"""오류 응답 (API 설계서 v0.7 보완 2.3).

모든 오류 본문을 {"error": {"code": "...", "message": "..."}} 형식으로 맞춘다.
충돌 대상처럼 추가 정보가 있으면 error.details 에 담는다(예: D-01 409 ALREADY_DISPATCHED).
- ApiError: 명세의 오류 코드(INVALID_PARAMETER, CAMERA_NOT_FOUND 등)를 직접 낼 때
- 요청 검증 실패(FastAPI 기본 422): 400 INVALID_PARAMETER
- 그 밖의 HTTPException(없는 경로 404, 허용하지 않는 메서드 405 등): 상태 코드별 코드
- 처리되지 않은 예외: 500 INTERNAL_ERROR (내용은 로그에만 남기고 응답에는 넣지 않음)
명세 2.3 표에 없는 코드(NOT_FOUND, METHOD_NOT_ALLOWED, INTERNAL_ERROR 등)는 경로·서버 오류용이다.
"""

import http
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger(__name__)

# HTTPException 상태 코드 → 오류 코드
_STATUS_CODES = {
    400: "INVALID_PARAMETER",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
}

# 기본 문구(Not Found 등)일 때 대신 쓰는 한국어 문구
_DEFAULT_MESSAGES = {
    404: "요청한 경로가 없습니다.",
    405: "허용하지 않는 메서드입니다.",
}


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: dict | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def invalid_parameter(message: str) -> ApiError:
    return ApiError(400, "INVALID_PARAMETER", message)


def camera_not_found() -> ApiError:
    return ApiError(404, "CAMERA_NOT_FOUND", "등록되지 않은 카메라입니다.")


def error_response(status_code: int, code: str, message: str, headers=None, details=None) -> JSONResponse:
    error = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return JSONResponse({"error": error}, status_code=status_code, headers=headers)


def _validation_message(exc: RequestValidationError) -> str:
    parts = []
    for err in exc.errors():
        path = err.get("loc", ())
        # R-02의 구분 유니온이 추가한 유형명 대신 실제 요청 JSON의 필드 경로를 표시한다.
        match path:
            case ["body", "rois", i, "rules", j] if err["type"] in ("union_tag_invalid", "union_tag_not_found"):
                path = (*path, "type")
            case ["body", "rois", i, "rules", j, _rule_type, *fields]:
                path = ("rois", i, "rules", j, *fields)
        loc = [str(x) for x in path if x not in ("query", "path", "body", "header")]
        name = ".".join(loc) or "요청"
        parts.append(f"{name}: {err.get('msg', '')}")
    return "요청 값이 올바르지 않습니다. " + "; ".join(parts)


async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
    return error_response(exc.status_code, exc.code, exc.message, details=exc.details)


async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    return error_response(400, "INVALID_PARAMETER", _validation_message(exc))


async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _STATUS_CODES.get(exc.status_code, "INTERNAL_ERROR" if exc.status_code >= 500 else "ERROR")
    message = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    try:
        if message == http.HTTPStatus(exc.status_code).phrase:
            message = _DEFAULT_MESSAGES.get(exc.status_code, message)
    except ValueError:
        pass
    return error_response(exc.status_code, code, message, headers=getattr(exc, "headers", None))


async def _unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    log.exception("처리되지 않은 오류: %s %s", request.method, request.url.path)
    return error_response(500, "INTERNAL_ERROR", "서버 오류가 발생했습니다.")


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _unhandled_error)
