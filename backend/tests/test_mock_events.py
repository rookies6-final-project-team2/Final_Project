"""W-03 목록 → 상세 → ROI. DB, 영상 원본, FFmpeg 없이 실행한다."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest

from app.mock import app
from app.mock_media import bbox_at

BASE = "/api/v1/events"
FIXTURES = Path(__file__).resolve().parents[2] / "docs/interface/mock/api"


def get(path):
    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path)

    return asyncio.run(run())


def sample(number):
    response = get(f"{BASE}/14500000-0000-4000-8000-{number:012d}")
    assert response.status_code == 200
    return response.json()


def test_list_and_details_match_original_examples_and_rois():
    rows = get(BASE).json()["items"]
    by_id = {row["event_id"]: row for row in rows}
    assert len(rows) == len(by_id) == 12
    for row in json.loads((FIXTURES / "events_list.json").read_text(encoding="utf-8"))["items"]:
        assert by_id[row["event_id"]] == row
    rois = get("/api/v1/cameras/cam1/rois").json()["rois"]
    for row in rows:
        event = get(f"{BASE}/{row['event_id']}").json()
        for key in (event.keys() & row.keys()) - {"operator_label"}:
            assert event[key] == row[key]
        assert event["roi_id"] in {r["roi_id"] for r in rois}
        assert event["review"]["status"] == row["review_status"]
        assert event["quick"]["status"] == row["quick_status"]
        assert event["snapshot"] is None
        assert event["clip"]["start_at"] == event["entered_at"] - 10_000
        assert event["clip"]["end_at"] == (event["ended_at"] or event["started_at"]) + 10_000
        if event["ended_at"] is None:
            assert event["clip_assessment"]["last_success"] is None
            assert event["suspected_false_positive"] == (row["quick_status"] == "NOT_PERSON")


def test_intrusion_time_and_recording_gap():
    event = sample(1)
    assert event["review"] == {"status": "WAITING", "reviewed_at": None, "reviewed_by": None}
    assert event["dispatch"] is event["clip_assessment"] is None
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
    event = sample(1)
    snap = event["snapshot"]
    assert snap["track_id"] == 7 and snap["bbox"] == bbox and snap["ts"] == event["started_at"]
    assert get(snap["url"]).content == b"jpeg"
    assert get("/api/v1/mock/snapshots/8.jpg").status_code == 404
    assert get(f"{BASE}/3f1c2a9e-6b1d-4c3e-9a51-2d7c0f8e4b11").json()["snapshot"] is None
