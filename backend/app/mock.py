"""W-03 개발용 조회 서버. 실제 백엔드의 DB·MQTT 작업과 분리해 실행한다."""

from fastapi import FastAPI, Path

from app.api.errors import ApiError, install_error_handlers
from app.db.seed import ROI_FULL, default_roi_config

app = FastAPI(title="AIVIS W-03 mock")
install_error_handlers(app)

# dataset-test.mp4에서 화면 아래로 들어온 대상의 발이 왼쪽으로 빠져나가는 구역.
# 웹 침입 샘플의 cam1 / roi-store와 연결한다. 좌표는 영상 좌상단 기준 0~1이다.
STORE = {
    "roi_id": "roi-store",
    "name": "매장 내부",
    "polygon": [[0.15, 0.52], [0.64, 0.52], [0.72, 0.88], [0.15, 0.88]],
    "enabled": True,
    "rules": [
        {"type": "intrusion", "min_ms": 1000, "clear_ms": 2000, "schedule": None},
        {"type": "loitering", "dwell_ms": 30000, "clear_ms": 3000, "schedule": None},
    ],
}


@app.get("/api/v1/cameras/{camera_id}/rois")
async def get_rois(camera_id: str = Path(pattern=r"^[a-z0-9-]+$")):
    """R-01 카메라별 ROI 조회 (API 설계서 6장). 엔진 상태 수신 전이라 applied는 null이다."""
    if camera_id == "cam1":
        return {
            "camera_id": camera_id,
            "config_version": 1,
            "updated_at": 1795440000000,
            "common": {"track_lost_ms": 1500, "cooldown_ms": 10000},
            "rois": [STORE, ROI_FULL],
            "applied": None,
        }
    if camera_id == "cam2":
        return {"camera_id": camera_id, **default_roi_config(), "applied": None}
    raise ApiError(404, "CAMERA_NOT_FOUND", "등록되지 않은 카메라입니다.")
