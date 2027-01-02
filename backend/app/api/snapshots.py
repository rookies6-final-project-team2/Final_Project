"""근거 프레임 이미지 GET /api/v1/snapshots/{camera_id}/{file_name} (E-02·L-02 snapshot.url).

엔진이 SNAPSHOT_DIR 에 저장한 JPEG 를 그대로 내려준다. 형식이 틀리거나 파일이 없으면 404 SNAPSHOT_NOT_FOUND.
S3 presigned URL 로 바꾸면 이 라우터는 쓰지 않는다(app/snapshots.py 참고).
"""

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

from app.api.errors import ApiError
from app.snapshots import SnapshotSettings

router = APIRouter(prefix="/api/v1", tags=["snapshots"])


def snapshot_settings(request: Request) -> SnapshotSettings:
    """lifespan 에서 만든 설정. 테스트처럼 lifespan 없이 띄우면 환경변수에서 읽는다."""
    settings = getattr(request.app.state, "snapshot_settings", None)
    return settings if settings is not None else SnapshotSettings.from_env()


@router.get("/snapshots/{camera_id}/{file_name}", response_class=FileResponse)
async def get_snapshot(request: Request, camera_id: str, file_name: str):
    path = snapshot_settings(request).file_for(camera_id, file_name)
    if path is None:
        raise ApiError(404, "SNAPSHOT_NOT_FOUND", "근거 프레임이 없습니다.")
    # 파일 이름이 event_id 라 내용이 바뀌지 않는다
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})
