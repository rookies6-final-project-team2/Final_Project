# =============================================================
# 백엔드 이미지 (FastAPI + MQTT 구독·저장)
#  - 실행: python -m app (uvicorn 워커 1개, backend/README.md)
#  - 마이그레이션·시드는 기동 때 자동으로 하지 않음
#    docker compose run --rm backend alembic upgrade head
#    docker compose run --rm backend python -m app.db.seed
#  - 비밀값(DB·MQTT 계정)은 이미지에 넣지 않고 실행 때 환경변수로 받음
# =============================================================
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 의존성을 먼저 설치해 코드만 바뀔 때는 이 층을 다시 쓰게 함
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# root가 아닌 사용자로 실행
RUN useradd --system --uid 10001 --no-create-home backend
USER backend

# 컨테이너 밖(포트 연결)에서 접속할 수 있게 모든 주소에 바인딩. 호스트 쪽 공개 범위는 compose가 정함
ENV BACKEND_HOST=0.0.0.0 \
    BACKEND_PORT=8000
EXPOSE 8000

CMD ["python", "-m", "app"]
