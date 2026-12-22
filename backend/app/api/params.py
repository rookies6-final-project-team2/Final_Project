"""API 경로 매개변수의 공통 검증 규칙."""

from typing import Annotated

from fastapi import Path

CameraIdPath = Annotated[str, Path(pattern=r"^[a-z0-9-]+$")]
