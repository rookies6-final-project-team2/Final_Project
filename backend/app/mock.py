"""W-03 개발용 조회 서버. 실제 백엔드의 DB·MQTT 작업과 분리해 실행한다."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI, Path as PathParam, Query, Response
from fastapi.responses import FileResponse

from app.api import events
from app.api.cursor import decode_cursor, encode_cursor
from app.api.errors import ApiError, install_error_handlers, invalid_parameter
from app.db.seed import ROI_FULL, default_roi_config
from app.mock_events import COMMON, DETAILS, DETECTION_GAP_EVENT, INTRUSION, LEAVING, LOITERING, list_item
from app.mock_media import DEMO_TRACKS, detections, load_snapshots, load_tracks, prepare_clips, verify_samples
from app.query.events import SORTS


@asynccontextmanager
async def lifespan(app: FastAPI):
    directory = os.getenv("W03_SAMPLE_DIR")
    if not directory:
        yield
        return
    with TemporaryDirectory(prefix="w03-") as output:
        path = Path(directory)
        verify_samples(path)
        tracks = load_tracks(path)
        snapshots = load_snapshots(path, INTRUSION["min_ms"], tracks)
        app.state.clips = prepare_clips(path, Path(output), DETAILS.values())
        app.state.tracks = tracks
        app.state.snapshots = snapshots
        try:
            yield
        finally:
            app.state.tracks = DEMO_TRACKS
            app.state.snapshots = {}
            app.state.clips = {}


app = FastAPI(title="AIVIS W-03 mock", lifespan=lifespan)
app.state.tracks = DEMO_TRACKS
app.state.snapshots = {}
app.state.clips = {}
install_error_handlers(app)

# dataset-test.mp4에서 화면 아래로 들어온 대상의 발이 왼쪽으로 빠져나가는 구역.
# 웹 침입 샘플의 cam1 / roi-store와 연결한다. 좌표는 영상 좌상단 기준 0~1이다.
STORE = {
    "roi_id": "roi-store",
    "name": "매장 내부",
    "polygon": [[0.15, 0.52], [0.64, 0.52], [0.72, 0.88], [0.15, 0.88]],
    "enabled": True,
    "rules": [INTRUSION, LOITERING],
}

# 기존 목록의 배회 이벤트가 참조하는 docs/interface/samples/roi_cam1.json 출입구.
ENTRANCE = {
    "roi_id": "roi-entrance",
    "name": "출입구",
    "polygon": [[0.05, 0.4], [0.25, 0.4], [0.25, 0.95], [0.05, 0.95]],
    "enabled": True,
    "rules": [LOITERING, LEAVING],
}


@app.get("/api/v1/cameras/{camera_id}/rois")
async def get_rois(camera_id: str = PathParam(pattern=r"^[a-z0-9-]+$")):
    """R-01 카메라별 ROI 조회 (API 설계서 6장). 엔진 상태 수신 전이라 applied는 null이다."""
    if camera_id == "cam1":
        return {
            "camera_id": camera_id,
            "config_version": 1,
            "updated_at": 1795440000000,
            "common": COMMON,
            "rois": [STORE, ENTRANCE, ROI_FULL],
            "applied": None,
        }
    if camera_id == "cam2":
        return {"camera_id": camera_id, **default_roi_config(), "applied": None}
    raise ApiError(404, "CAMERA_NOT_FOUND", "등록되지 않은 카메라입니다.")


def _event(event_id: str):
    if event_id not in DETAILS:
        raise ApiError(404, "EVENT_NOT_FOUND", "해당 이벤트가 없습니다.")
    return DETAILS[event_id]


@app.get("/api/v1/events/{event_id}/detections")
async def get_detections(event_id: str, step: int = Query(default=1, ge=1)):
    """E-03 이벤트 대상 한 명의 검출 프레임과 검출 공백 (API 설계서 7.3)."""
    return detections(_event(event_id), app.state.tracks, step, simulate_gap=event_id == DETECTION_GAP_EVENT)


CLIP_ERRORS = {
    "recording": (409, "CLIP_RECORDING", "녹화를 반영하는 중입니다."),
    "expired": (404, "CLIP_EXPIRED", "보관 기간이 지났습니다."),
    "unavailable": (404, "CLIP_UNAVAILABLE", "이 구간의 녹화가 없습니다."),
}


@app.get("/api/v1/events/{event_id}/clip", response_class=FileResponse)
async def get_clip(event_id: str, segment_start_at: int | None = None):
    """E-04. segment_start_at은 상대 재생 시간이 아닌 E-02 구간의 시작 시각(ms)이다."""
    clip = _event(event_id)["clip"]
    if clip["status"] in CLIP_ERRORS:
        raise ApiError(*CLIP_ERRORS[clip["status"]])
    starts = [segment["start_at"] for segment in clip["segments"]]
    start = starts[0] if segment_start_at is None else segment_start_at
    if start not in starts:
        raise ApiError(404, "CLIP_SEGMENT_NOT_FOUND", "구간 목록을 다시 조회하세요.")
    path = app.state.clips.get((event_id, start))
    if not path or not path.is_file():
        raise ApiError(502, "UPSTREAM_ERROR", "샘플 영상을 불러올 수 없습니다.")
    return FileResponse(path, media_type="video/mp4")


@app.get("/api/v1/mock/clips/{event_id}.mp4", response_class=FileResponse)
async def direct_clip(event_id: str):
    """녹화 공백이 없는 이벤트의 전체 클립 URL을 로컬에서 재현한다."""
    if not _has_direct_clip(_event(event_id)):
        raise ApiError(404, "NOT_FOUND", "직접 재생할 클립이 없습니다.")
    return await get_clip(event_id)


def _has_direct_clip(detail):
    clip = detail["clip"]
    return (
        clip["status"] == "ready"
        and not clip["gaps"]
        and (detail["event_id"], clip["start_at"]) in app.state.clips
    )


@app.get("/api/v1/events/{event_id}")
async def get_event_detail(event_id: str):
    """E-02 이벤트 상세. 경로의 ID만으로 같은 화면 상태를 다시 조회한다."""
    detail = _event(event_id)
    if _has_direct_clip(detail):
        detail = {**detail, "clip": {**detail["clip"], "url": f"/api/v1/mock/clips/{event_id}.mp4"}}
    # 같은 track_id를 쓰는 과거 목록 예시에는 이 영상의 스냅샷을 붙이지 않는다.
    track_id = detail["track_id"]
    snapshots = app.state.snapshots
    if detail["clip"]["status"] == "ready" and track_id in snapshots:
        bbox, _ = snapshots[track_id]
        return {
            **detail,
            "snapshot": {
                "ts": detail["started_at"],
                "track_id": track_id,
                "bbox": bbox,
                "url": f"/api/v1/mock/snapshots/{track_id}.jpg",
            },
        }
    return detail


@app.get("/api/v1/mock/snapshots/{track_id}.jpg", response_class=Response)
async def get_snapshot(track_id: int):
    """E-02에서 참조하는 시작 프레임 JPEG만 반환한다."""
    snapshots = app.state.snapshots
    if track_id not in snapshots:
        raise ApiError(404, "NOT_FOUND", "근거 프레임이 없습니다.")
    return Response(snapshots[track_id][1], media_type="image/jpeg")


@app.get("/api/v1/events", response_model=events.EventListResponse, response_model_exclude_unset=True)
async def get_events(
    camera_id: list[str] = Query(default=[]),
    type: list[events.EventType] = Query(default=[]),
    state: list[events.StateFilter] = Query(default=[]),
    review_status: list[events.ReviewStatus] = Query(default=[]),
    priority: list[events.Priority] = Query(default=[]),
    clip_status: list[events.ClipStatus] = Query(default=[]),
    label: list[events.LabelFilter] = Query(default=[]),
    from_: int | None = Query(default=None, alias="from"),
    to: int | None = None,
    updated_since: int | None = None,
    sort: events.Sort = "desc",
    size: int = Query(default=20, ge=1, le=100),
    cursor: str | None = None,
    include_total: bool = False,
):
    """W-02에서 W-03 샘플을 고를 수 있도록 상세와 같은 메모리 데이터를 E-01로 제공한다."""
    events.check_camera_ids(camera_id)
    if from_ is not None and to is not None and from_ > to:
        raise invalid_parameter("from은 to보다 클 수 없습니다.")
    rows = [
        row
        for row in map(list_item, DETAILS.values())
        if (not camera_id or row.camera_id in camera_id)
        and (not type or row.type in type)
        and (not state or ("open" if row.ended_at is None else "closed") in state)
        and (not review_status or row.review_status in review_status)
        and (not priority or row.priority in priority)
        and (not clip_status or row.clip_status in clip_status)
        and (not label or (row.operator_label or "none") in label)
        and (from_ is None or row.started_at >= from_)
        and (to is None or row.started_at <= to)
        and (updated_since is None or row.updated_at >= updated_since)
    ]
    spec = SORTS["updated" if updated_since is not None else sort]

    def key(row):
        return [*(getattr(row, column.name) for column in spec.columns), row.event_id]

    total = len(rows)
    rows.sort(key=key, reverse=spec.descending)
    if cursor:
        after = decode_cursor(cursor, spec.name, spec.key_types)
        after[-1] = str(after[-1])
        rows = [row for row in rows if (key(row) < after if spec.descending else key(row) > after)]
    next_cursor = encode_cursor(spec.name, key(rows[size - 1])) if len(rows) > size else None
    result = {"items": rows[:size], "next_cursor": next_cursor}
    if include_total:
        result["total_count"] = total
    return result
