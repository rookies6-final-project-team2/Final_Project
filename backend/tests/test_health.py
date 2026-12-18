"""H-01 헬스체크 테스트 (DB·MQTT 불필요). 기준: API 설계서 v0.7 보완 H-01."""

import asyncio

from app.api.health import health
from app.config import server_bind
from app.main import app


def test_health_route_registered():
    # include_router 구현이 버전마다 달라 app.routes 대신 OpenAPI 경로로 확인
    assert "get" in app.openapi()["paths"]["/api/v1/health"]


def test_health_body():
    assert asyncio.run(health()) == {"status": "ok"}


def test_server_bind_default(monkeypatch):
    monkeypatch.delenv("BACKEND_HOST", raising=False)
    monkeypatch.delenv("BACKEND_PORT", raising=False)
    assert server_bind() == ("127.0.0.1", 8000)


def test_server_bind_env(monkeypatch):
    monkeypatch.setenv("BACKEND_HOST", "0.0.0.0")
    monkeypatch.setenv("BACKEND_PORT", "8001")
    assert server_bind() == ("0.0.0.0", 8001)
