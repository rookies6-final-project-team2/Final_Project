"""H-01 헬스체크 (API 설계서 v0.7 보완 H-01).

인증 없이 200 {"status": "ok"}만 돌려준다. 버전·내부 상태(DB·MQTT 연결)는 넣지 않는다.
compose healthcheck가 이 경로를 쓴다.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
