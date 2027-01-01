"""W-03 목록 → 상세 → ROI. DB, 영상 원본, FFmpeg 없이 실행한다."""

import asyncio
import hashlib
import json
from pathlib import Path

import httpx
import pytest

from app.mock import app
from app import mock_media
from app.mock_media import bbox_at, load_tracks

BASE = "/api/v1/events"
FIXTURES = Path(__file__).resolve().parents[2] / "docs/interface/mock/api"


@pytest.mark.parametrize("filename", ["dataset-test.mp4", "dataset-bbox-keyframes.json"])
def test_sample_pair_checked_before_decoding(filename, tmp_path, monkeypatch):
    for name in mock_media.SAMPLE_SHA256:
        data = name.encode()
        (tmp_path / name).write_bytes(data)
        monkeypatch.setitem(mock_media.SAMPLE_SHA256, name, hashlib.sha256(data).hexdigest())
    mock_media.verify_samples(tmp_path)
    monkeypatch.setenv("W03_SAMPLE_DIR", str(tmp_path))

    async def start():
        async with app.router.lifespan_context(app):
            pytest.fail("검증 실패 시 서버를 시작하면 안 됩니다.")

    path = tmp_path / filename
    path.write_bytes(b"wrong version")
    with pytest.raises(ValueError, match=f"{filename} SHA-256"):
        asyncio.run(start())
    path.unlink()
    with pytest.raises(ValueError, match=f"{filename}.*W03_SAMPLE_DIR"):
        asyncio.run(start())


def get(path, **kwargs):
    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path, **kwargs)

    return asyncio.run(run())


def sample(number):
    response = get(f"{BASE}/14500000-0000-4000-8000-{number:012d}")
    assert response.status_code == 200
    return response.json()


def test_list_and_details_match_original_examples_and_rois():
    rows = get(BASE).json()["items"]
    by_id = {row["event_id"]: row for row in rows}
    assert len(rows) == len(by_id) == 13
    assert {row["type"] for row in rows} == {"intrusion", "loitering", "leaving", "fall"}
    for row in json.loads((FIXTURES / "events_list.json").read_text(encoding="utf-8"))["items"]:
        assert by_id[row["event_id"]] == row
    rois = get("/api/v1/cameras/cam1/rois").json()["rois"]
    for row in rows:
        event = get(f"{BASE}/{row['event_id']}").json()
        for key in (event.keys() & row.keys()) - {"operator_label"}:
            assert event[key] == row[key]
        assert event["roi_id"] in {r["roi_id"] for r in rois}
        assert event["review"]["status"] == row["review_status"]
        assert event["review"]["reviewed_at"] == row["reviewed_at"]
        dispatch = event["dispatch"] or {}
        assert dispatch.get("status") == row["dispatch_status"]
        assert dispatch.get("dispatch_id") == row["dispatch_id"]
        assert (row["review_status"] == "DISPATCHED") == bool(dispatch)
        assert (event["operator_label"] or {}).get("label") == row["operator_label"]
        assert event["quick"]["status"] == row["quick_status"]
        assert event["snapshot"] is None
        assert event["clip"]["start_at"] == event["entered_at"] - 10_000
        assert event["clip"]["end_at"] == (event["ended_at"] or event["started_at"]) + 10_000
        if event["ended_at"] is None:
            assert event["clip_assessment"]["last_success"] is None
            assert event["suspected_false_positive"] == (row["quick_status"] == "NOT_PERSON")


def test_leaving_is_closed_but_waiting_for_review():
    prior, event = sample(1), sample(8)
    assert prior["track_id"] == event["track_id"]
    assert 0 < event["started_at"] - prior["ended_at"] < event["rule"]["lookback_ms"]
    assert event["end_reason"] == "instant" and event["started_at"] == event["ended_at"]
    assert event["clip_assessment"] is event["dispatch"] is None
    assert event["roi_id"] == "roi-entrance"
    rows = get(f"{BASE}?type=leaving&state=closed&review_status=WAITING").json()["items"]
    assert [row["event_id"] for row in rows] == [event["event_id"]]
    assert not get(f"{BASE}?type=leaving&review_status=DISPATCHED").json()["items"]


def test_intrusion_time_and_recording_gap():
    event = sample(1)
    assert event["review"] == {"status": "WAITING", "reviewed_at": None, "reviewed_by": None, "reviewed_by_name": None}
    assert event["dispatch"] is event["clip_assessment"] is None
    event = sample(3)
    origin = event["entered_at"] - 16_500
    assert event["started_at"] == origin + 17_500
    assert event["ended_at"] == origin + 19_333
    clip = event["clip"]
    assert clip["segments"] == [{"start_at": origin + 6500, "end_at": origin + 24_000}]
    assert clip["gaps"] == [{"start_at": origin + 24_000, "end_at": origin + 29_333}]
    rejected = sample(2)
    assert rejected["review"]["status"] == "REJECTED"
    assert rejected["review"]["reviewed_at"] and rejected["dispatch"] is None


@pytest.mark.parametrize("number, status", [(3, "SENT"), (4, "COMPLETED")])
def test_group_members_link_to_each_other(number, status):
    event, other = sample(number), sample(number + 10)
    dispatch = event["dispatch"]
    assert event["track_id"] != other["track_id"]
    assert event["review"]["status"] == "DISPATCHED"
    assert dispatch == other["dispatch"]
    assert dispatch["status"] == status
    assert dispatch["event_ids"] == [event["event_id"], other["event_id"]]
    assert event["review"]["reviewed_at"] <= dispatch["assigned_at"] <= dispatch["sent_at"]
    if status == "SENT":
        assert dispatch["completed_at"] is event["appearance"] is None
        assert dispatch["appearance_status"] == "PENDING"
    else:
        assert dispatch["completed_at"] > dispatch["sent_at"]
        assert dispatch["appearance_status"] == "DONE"
        assert event["appearance"]["source"] == "appearance"


def test_assessment_and_false_positive_override():
    for number, kind in [(5, "loitering"), (6, "fall"), (7, "fall")]:
        event = sample(number)
        assert event["type"] == kind and event["quick"]["status"] == "PERSON"
        result = event["clip_assessment"]["last_success"]
        assert result["is_false_positive"] == event["suspected_false_positive"] == (number == 7)
        assert result["dispatch_needed"] == (number != 7)
        assert (event["priority"] == "LOW") == (number == 7)


def test_mock_paging_and_filters():
    query = f"{BASE}?type=intrusion&review_status=DISPATCHED&review_status=REJECTED&size=2&include_total=true"
    first = get(query).json()
    assert first["total_count"] == 6
    second = get(query + "&cursor=" + first["next_cursor"]).json()
    assert second["total_count"] == 6
    assert [r["dispatch_status"] for r in first["items"] + second["items"]] == [
        "COMPLETED",
        "COMPLETED",
        "SENT",
        "SENT",
    ]
    assert get(f"{BASE}?size=0").status_code == 400
    assert get(f"{BASE}?from=2&to=1").status_code == 400
    response = get(f"{BASE}/missing")
    assert response.status_code == 404
    assert response.json() == json.loads(
        (FIXTURES / "error_event_not_found.json").read_text(encoding="utf-8")
    )


def test_snapshot_links_to_its_start_frame_only(monkeypatch):
    bbox = bbox_at([[1, 0, 0, 0.5, 0.5], [3, 0.5, 0.5, 1, 1]], 2)
    assert bbox == [0.25, 0.25, 0.75, 0.75]
    monkeypatch.setattr(app.state, "snapshots", {7: (bbox, b"jpeg")}, raising=False)
    event = sample(3)
    snap = event["snapshot"]
    assert snap["track_id"] == 7 and snap["bbox"] == bbox and snap["ts"] == event["started_at"]
    assert get(snap["url"]).content == b"jpeg"
    assert get("/api/v1/mock/snapshots/8.jpg").status_code == 404
    assert get(f"{BASE}/3f1c2a9e-6b1d-4c3e-9a51-2d7c0f8e4b11").json()["snapshot"] is None


def detections_for(event, query=""):
    response = get(f"{BASE}/{event['event_id']}/detections{query}")
    assert response.status_code == 200
    return response.json()


def test_detections_single_target_and_time_range():
    first, second = sample(3), sample(13)
    boxes = []
    for event in (first, second):
        result = detections_for(event)
        assert result["event_id"] == event["event_id"]
        assert (result["width"], result["height"]) == (768, 432)
        frames = result["frames"]
        assert frames[0] == {"ts": event["clip"]["start_at"], "bbox": None, "conf": None}
        times = [f["ts"] for f in frames]
        assert times == sorted(set(times))
        assert times[-1] < event["clip"]["end_at"]
        assert all(set(f) == {"ts", "bbox", "conf"} for f in frames)
        assert all(f["conf"] == 0.9 for f in frames if f["bbox"] is not None)
        boxes.append(next(f["bbox"] for f in frames if f["ts"] == first["started_at"]))
    assert all(boxes) and boxes[0] != boxes[1]


def test_detection_gaps_are_independent_of_step_and_recording_gaps():
    event = sample(3)
    result = detections_for(event)
    gap, tail = result["gaps"]
    start = event["started_at"] + 500
    assert gap == {"start_ts": start, "end_ts": start + 500}
    assert tail == {"start_ts": event["clip"]["segments"][0]["end_at"], "end_ts": event["clip"]["end_at"]}
    frames = result["frames"]
    assert len(frames) == 288 - 78 - 6
    assert not any(start <= f["ts"] < start + 500 for f in frames)
    assert any(f["ts"] == start + 500 and f["bbox"] for f in frames)
    for step in (1, 5, 1000):
        assert detections_for(event, f"?step={step}") == {**result, "frames": frames[::step]}


def test_missing_detections_and_errors():
    event = sample(5)
    result = detections_for(event)
    assert result["frames"] == []
    assert result["gaps"] == [{"start_ts": event["clip"]["start_at"], "end_ts": event["clip"]["end_at"]}]
    missing = get(f"{BASE}/missing/detections")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "EVENT_NOT_FOUND"
    for step in ("0", "-1", "1.5", "abc"):
        response = get(f"{BASE}/{event['event_id']}/detections?step={step}")
        assert response.status_code == 400 and response.json()["error"]["code"] == "INVALID_PARAMETER"


def test_external_keyframes_are_interpolated_by_track(tmp_path, monkeypatch):
    labels = {
        "source_video": "dataset-test.mp4",
        "fps": 12,
        "frame_count": 288,
        "width": 768,
        "height": 432,
        "coordinate_format": "normalized_xyxy",
        "person_tracks": [
            [],
            [[210, 0, 0, 0.2, 0.2], [218, 0.2, 0.2, 0.4, 0.4]],
            [[209, 0.4, 0.4, 0.6, 0.6], [211, 0.6, 0.6, 0.8, 0.8]],
        ],
    }
    path = tmp_path / "dataset-bbox-keyframes.json"
    path.write_text(json.dumps(labels), encoding="utf-8")
    monkeypatch.setattr(app.state, "tracks", load_tracks(tmp_path))
    for number, expected in [(3, [0.5, 0.5, 0.7, 0.7]), (13, [0.1, 0.1, 0.3, 0.3])]:
        event = sample(number)
        frames = detections_for(event)["frames"]
        assert next(f["bbox"] for f in frames if f["ts"] == event["started_at"]) == pytest.approx(expected)
    labels["person_tracks"][2][0][1] = -1
    path.write_text(json.dumps(labels), encoding="utf-8")
    with pytest.raises(ValueError):
        load_tracks(tmp_path)


@pytest.mark.parametrize("number", [3, 13])
def test_clip_single_segment_and_range(number, tmp_path, monkeypatch):
    event = sample(number)
    clip = event["clip"]
    (segment,) = clip["segments"]
    start = segment["start_at"]
    assert start == clip["start_at"]
    full = number == 13
    if full:
        assert clip["gaps"] == []
        assert segment["end_at"] == event["ended_at"] + 10_000
    else:
        assert clip["gaps"] == [{"start_at": segment["end_at"], "end_at": clip["end_at"]}]
    path = tmp_path / "test.mp4"
    path.write_bytes(b"0123456789")
    monkeypatch.setattr(app.state, "clips", {(event["event_id"], start): path})
    url = f"{BASE}/{event['event_id']}/clip"
    direct = sample(number)["clip"]["url"]
    assert bool(direct) == full
    for route in [url, f"{url}?segment_start_at={start}"] + ([direct] if full else []):
        assert get(route).content == path.read_bytes()
        partial = get(route, headers={"Range": "bytes=3-5"})
        assert partial.status_code == 206 and partial.content == b"345"
        assert partial.headers["content-range"] == "bytes 3-5/10"
        assert partial.headers["content-type"] == "video/mp4"
    assert get(url, headers={"Range": "bytes=100-"}).status_code == 416


@pytest.mark.parametrize(
    "suffix, status, code",
    [
        ("14500000-0000-4000-8000-000000000003/clip", 502, "UPSTREAM_ERROR"),
        ("14500000-0000-4000-8000-000000000003/clip?segment_start_at=0", 404, "CLIP_SEGMENT_NOT_FOUND"),
        ("14500000-0000-4000-8000-000000000005/clip", 404, "CLIP_UNAVAILABLE"),
        ("c4e7b913-5a2f-4d86-b0e1-9f3a7c2d8e45/clip", 409, "CLIP_RECORDING"),
        ("3f1c2a9e-6b1d-4c3e-9a51-2d7c0f8e4b11/clip", 404, "CLIP_EXPIRED"),
        ("missing/clip", 404, "EVENT_NOT_FOUND"),
    ],
)
def test_clip_error(suffix, status, code):
    response = get(f"{BASE}/{suffix}")
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_only_two_people_have_media(monkeypatch):
    monkeypatch.setattr(app.state, "snapshots", {n: ([0, 0, 1, 1], b"jpeg") for n in (7, 8)})
    linked = {}
    for row in get(BASE).json()["items"]:
        url = f"{BASE}/{row['event_id']}"
        event = get(url).json()
        clip = event["clip"]
        if clip["segments"]:
            assert event["snapshot"] and detections_for(event)["frames"]
            linked[event["event_id"]] = event["track_id"]
        else:
            assert clip["status"] != "ready"
            assert clip["url"] is event["snapshot"] is None
            assert detections_for(event)["frames"] == []
            assert get(url + "/clip").status_code in (404, 409)
            assert get(f"/api/v1/mock/clips/{row['event_id']}.mp4").status_code == 404
    assert linked == {sample(3)["event_id"]: 7, sample(13)["event_id"]: 8}
