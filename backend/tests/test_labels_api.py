"""L-01 관제 라벨 저장·삭제, L-02 라벨 목록 테스트 (API 설계서 7.5).

마이그레이션을 적용한 DB가 필요하다. DATABASE_URL이 없으면 건너뛴다.
임시 카메라와 이벤트를 만들고 지우는 일은 test_events_api.py의 Ctx·run을 같이 쓴다.
"""

import os
import uuid

import httpx
import pytest

from app.main import app
from app.realtime.hub import SseHub
from tests.test_events_api import T0, Ctx, eid, run

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL 없음")

MANNEQUIN = {"label": "FALSE_POSITIVE", "false_positive_type": "mannequin", "memo": "진열대 마네킹"}


def run_labels(fn):
    """테스트마다 새 SSE 허브를 붙이고 구독을 하나 열어 알림을 확인한다."""

    async def wrapped(c: Ctx):
        app.state.hub = SseHub()
        _, sub = app.state.hub.subscribe(None)
        await fn(c, sub)

    run(wrapped)


async def put(c: Ctx, event_id: str, body: dict) -> httpx.Response:
    return await c.client.put(f"/api/v1/events/{event_id}/label", json=body)


async def remove(c: Ctx, event_id: str) -> httpx.Response:
    return await c.client.delete(f"/api/v1/events/{event_id}/label")


async def detail(c: Ctx, event_id: str) -> dict:
    res = await c.get(f"/api/v1/events/{event_id}")
    assert res.status_code == 200, res.text
    return res.json()


def test_save_is_shown_in_list_and_detail():
    async def fn(c: Ctx, sub):
        e = await c.add_event(1, T0, reviewed_at=T0 + 1, priority="LOW")
        res = await put(c, e, MANNEQUIN)
        assert res.status_code == 200, res.text
        body = res.json()
        labeled_at = body["labeled_at"]
        assert body == {"event_id": e, **MANNEQUIN, "labeled_by": None, "labeled_at": labeled_at}

        d = await detail(c, e)
        assert d["operator_label"] == {**MANNEQUIN, "labeled_by": None, "labeled_at": labeled_at}
        assert d["updated_at"] == labeled_at
        assert (d["priority"], d["review"]["status"]) == ("LOW", "REJECTED")  # 라벨과 별개
        assert await c.ids(label="FALSE_POSITIVE") == [e]
        assert await c.ids(label="none") == []

    run_labels(fn)


def test_save_again_overwrites():
    async def fn(c: Ctx, sub):
        e = await c.add_event(1, T0)
        await put(c, e, MANNEQUIN)
        assert (await put(c, e, {"label": "PERSON"})).status_code == 200
        label = (await detail(c, e))["operator_label"]
        assert (label["label"], label["false_positive_type"], label["memo"]) == ("PERSON", None, None)

    run_labels(fn)


def test_person_drops_false_positive_type():
    async def fn(c: Ctx, sub):
        e = await c.add_event(1, T0)
        res = await put(c, e, {"label": "PERSON", "false_positive_type": "object"})
        assert res.status_code == 200, res.text
        assert res.json()["false_positive_type"] is None
        assert (await detail(c, e))["operator_label"]["false_positive_type"] is None

    run_labels(fn)


def test_save_publishes_event_updated():
    async def fn(c: Ctx, sub):
        e = await c.add_event(1, T0)
        body = (await put(c, e, MANNEQUIN)).json()
        msg = await sub.next()
        assert (msg.event, msg.camera_id) == ("event.updated", c.cam)
        assert msg.data == {"event_id": e, "updated_at": body["labeled_at"], "priority": "NORMAL"}

    run_labels(fn)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"label": "UNKNOWN"},
        {"label": "FALSE_POSITIVE"},
        {"label": "FALSE_POSITIVE", "false_positive_type": "cat"},
    ],
)
def test_invalid_body_is_400_and_not_saved(body):
    async def fn(c: Ctx, sub):
        e = await c.add_event(1, T0)
        res = await put(c, e, body)
        assert (res.status_code, res.json()["error"]["code"]) == (400, "INVALID_PARAMETER")
        assert (await detail(c, e))["operator_label"] is None
        assert sub._queue.empty()

    run_labels(fn)


def test_unknown_event():
    async def fn(c: Ctx, sub):
        res = await put(c, "abc", MANNEQUIN)
        assert (res.status_code, res.json()["error"]["code"]) == (400, "INVALID_PARAMETER")
        res = await put(c, str(uuid.uuid4()), MANNEQUIN)
        assert (res.status_code, res.json()["error"]["code"]) == (404, "EVENT_NOT_FOUND")
        assert sub._queue.empty()

    run_labels(fn)


def test_delete_clears_label_and_publishes():
    async def fn(c: Ctx, sub):
        e = await c.add_event(1, T0)
        await put(c, e, MANNEQUIN)
        await sub.next()  # 저장 알림
        res = await remove(c, e)
        assert (res.status_code, res.content) == (204, b"")
        d = await detail(c, e)
        assert d["operator_label"] is None
        assert await c.ids(label="none") == [e]
        msg = await sub.next()
        assert msg.event == "event.updated"
        assert msg.data == {"event_id": e, "updated_at": d["updated_at"], "priority": "NORMAL"}

    run_labels(fn)


def test_delete_without_label_changes_nothing():
    async def fn(c: Ctx, sub):
        e = await c.add_event(1, T0)
        assert (await remove(c, e)).status_code == 204
        assert (await detail(c, e))["updated_at"] == T0
        assert sub._queue.empty()

    run_labels(fn)


def test_delete_unknown_event():
    async def fn(c: Ctx, sub):
        res = await remove(c, "abc")
        assert (res.status_code, res.json()["error"]["code"]) == (400, "INVALID_PARAMETER")
        res = await remove(c, str(uuid.uuid4()))
        assert (res.status_code, res.json()["error"]["code"]) == (404, "EVENT_NOT_FOUND")

    run_labels(fn)


# ---------- L-02 라벨 목록 ----------


async def add_labeled(c: Ctx) -> dict[str, str]:
    """라벨 3건과 라벨 없는 1건. 오래된 순서는 unlabeled, object, mannequin, person이다."""
    ids = {
        "object": await c.add_event(4, T0 + 1, vlm_input={"snapshot": None, "bbox": [0.1, 0.2, 0.3, 0.4]}),
        "mannequin": await c.add_event(
            1, T0 + 5, type="fall", clip_status="DONE", clip_result={"is_false_positive": True}
        ),
        "person": await c.add_event(
            2, T0 + 5, vlm_input={"snapshot": {"ts": T0 + 5, "path": f"{c.cam}/{eid(2)}.jpg"}, "bbox": [0.5, 0.5, 0.6, 0.9]}
        ),  # mannequin과 같은 시각이면 event_id 순
        "unlabeled": await c.add_event(3, T0),
    }
    # 저장한 순서와 상관없이 발생 시각 순이어야 한다
    await put(c, ids["person"], {"label": "PERSON"})
    await put(c, ids["mannequin"], MANNEQUIN)
    await put(c, ids["object"], {"label": "FALSE_POSITIVE", "false_positive_type": "object"})
    return ids


async def labels(c: Ctx, **params) -> dict:
    res = await c.get("/api/v1/labels", camera_id=c.cam, **params)
    assert res.status_code == 200, res.text
    return res.json()


async def label_ids(c: Ctx, **params) -> list[str]:
    return [i["event_id"] for i in (await labels(c, **params))["items"]]


def test_list_items_oldest_first():
    async def fn(c: Ctx, sub):
        ids = await add_labeled(c)
        body = await labels(c)
        assert [i["event_id"] for i in body["items"]] == [ids["object"], ids["mannequin"], ids["person"]]
        assert body["next_cursor"] is None

        first, second, third = body["items"]
        assert first == {
            "event_id": ids["object"], "camera_id": c.cam, "type": "intrusion", "started_at": T0 + 1,
            "label": "FALSE_POSITIVE", "false_positive_type": "object", "memo": None,
            "labeled_by": None, "labeled_at": first["labeled_at"], "snapshot": None,
            "bbox": [0.1, 0.2, 0.3, 0.4], "quick_status": "PENDING", "vlm_is_false_positive": None,
        }  # fmt: skip
        assert (second["memo"], second["bbox"], second["vlm_is_false_positive"]) == (
            "진열대 마네킹", None, True,
        )  # fmt: skip
        assert third["snapshot"] == {"ts": T0 + 5, "url": f"/api/v1/snapshots/{c.cam}/{eid(2)}.jpg"}

    run_labels(fn)


def test_list_filters():
    async def fn(c: Ctx, sub):
        ids = await add_labeled(c)
        assert await label_ids(c, label="PERSON") == [ids["person"]]
        assert await label_ids(c, label="FALSE_POSITIVE") == [ids["object"], ids["mannequin"]]
        assert await label_ids(c, false_positive_type="object") == [ids["object"]]
        assert await label_ids(c, false_positive_type=["object", "mannequin"]) == [
            ids["object"], ids["mannequin"],
        ]  # fmt: skip
        assert await label_ids(c, **{"from": T0 + 1, "to": T0 + 1}) == [ids["object"]]

        none = (await labels(c, label="none"))["items"]
        assert [i["event_id"] for i in none] == [ids["unlabeled"]]
        assert (none[0]["label"], none[0]["labeled_at"]) == (None, None)

        await remove(c, ids["person"])
        assert ids["person"] not in await label_ids(c)

    run_labels(fn)


def test_list_pages_without_gap_or_duplicate():
    async def fn(c: Ctx, sub):
        ids = await add_labeled(c)
        seen, params = [], {}
        for _ in range(3):
            body = await labels(c, size=1, **params)
            seen += [i["event_id"] for i in body["items"]]
            params = {"cursor": body["next_cursor"]}
        assert seen == [ids["object"], ids["mannequin"], ids["person"]]
        assert body["next_cursor"] is None

    run_labels(fn)


@pytest.mark.parametrize(
    "params",
    [
        {"label": "UNKNOWN"},
        {"false_positive_type": "cat"},
        {"camera_id": "CAM 1"},
        {"from": 5, "to": 1},
        {"size": 0},
        {"size": 101},
        {"cursor": "zz"},
    ],
)
def test_list_invalid_query_is_400(params):
    async def fn(c: Ctx, sub):
        res = await c.get("/api/v1/labels", **params)
        assert (res.status_code, res.json()["error"]["code"]) == (400, "INVALID_PARAMETER")

    run_labels(fn)
