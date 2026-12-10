"""환경변수 설정. 값은 루트 .env에 두고 .env.example에는 이름만 적는다."""

import os


def database_url() -> str:
    """SQLAlchemy 접속 주소 (postgresql+asyncpg://...). 없으면 바로 실패한다."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL 환경변수가 없습니다. 루트 .env를 확인하세요.")
    return url
