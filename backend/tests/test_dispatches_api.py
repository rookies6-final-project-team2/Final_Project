"""D-01~D-04 출동 API 테스트 (API 설계서 8장, 4장 SSE).

마이그레이션을 적용한 DB가 필요하다. DATABASE_URL이 없으면 건너뛴다.
관제 요원 1명과 출동 요원 2명을 테스트마다 만들고, 로그인은 의존성 교체로 대신한다.
자동 배치는 DB 전체의 출동 요원·대기 출동을 보므로, 다른 출동 요원이나 대기 출동이 있으면 배치 테스트는 건너뛴다.
"""

import asyncio
import os
import uuid

import pytest
from sqlalchemy import delete, func, or_, select, update

from app.api.dependencies import require_operator, require_responder
from app.db.models import Dispatch, Event, Operator
from app.main import app
from app.realtime.hub import SseHub
from tests.test_events_api import T0, Ctx, run

pytestmark = pytest.mark.skipif(not os.environ.get("DATABASE_URL"), reason="DATABASE_URL 없음")


class Users:
    def __init__(self) -> None:
        tag = uuid.uuid4().hex[:8]
        self.operator = {"user_id": f"op-{tag}", "name": "관제", "role": "OPERATOR"}
        self.r1 = {"user_id": f"r1-{tag}", "name": "요원1", "role": "RESPONDER"}
        self.r2 = {"user_id": f"r2-{tag}", "name": "요원2", "role": "RESPONDER"}
        self.current = self.operator

    @property
    def all(self):
        return [self.operator, self.r1, self.r2]


def run_dispatch(fn, responders=2):
    async def wrapped(c: Ctx):
        users = Users()
        made = [users.operator, users.r1, users.r2][: 1 + responders]
        async with c.engine.begin() as conn:
            for u in made:
                await conn.execute(
                    Operator.__table__.insert().values(
                        user_id=u["user_id"], login_id=u["user_id"], name=u["name"], role=u["role"], password_hash="x"
                    )
                )
        app.dependency_overrides[require_operator] = lambda: users.current
        app.dependency_overrides[require_responder] = lambda: users.current
        app.state.hub = SseHub()
        _, sub = app.state.hub.subscribe(None)
        ids = [u["user_id"] for u in made]
        try:
            await fn(c, users, sub)
        finally:
            app.dependency_overrides.clear()
            async with c.engine.begin() as conn:
                await conn.execute(update(Event).where(Event.camera_id == c.cam).values(dispatch_id=None, reviewed_by=None))
                await conn.execute(
                    delete(Dispatch).where(
                        or_(Dispatch.reviewed_by.in_(ids), Dispatch.assigned_responder_id.in_(ids))
                    )
                )
                await conn.execute(delete(Operator).where(Operator.user_id.in_(ids)))

    run(wrapped)


async def require_clean_pool(c: Ctx, users: Users) -> None:
    """배치 결과를 예측하려면 이 테스트의 요원만 있고 대기 출동이 없어야 한다."""
    mine = [users.r1["user_id"], users.r2["user_id"]]
    async with c.engine.connect() as conn:
        others = await conn.scalar(
            select(func.count()).select_from(Operator).where(Operator.role == "RESPONDER", Operator.user_id.not_in(mine))
        )
        pending = await conn.scalar(
            select(func.count()).select_from(Dispatch).where(Dispatch.dispatch_status == "PENDING")
        )
    if others or pending:
        pytest.skip("DB에 다른 출동 요원이나 대기 출동이 있어 배치 순서를 확인할 수 없음")


def drain(sub) -> list[tuple[str, dict]]:
    out = []
    while not sub._queue.empty():
        msg = sub._queue.get_nowait()
        if msg is not None:
            out.append((msg.event, msg.data))
    return out


async def dispatch(c: Ctx, *event_ids):
    return await c.client.post("/api/v1/dispatches", json={"event_ids": list(event_ids)})


async def reject(c: Ctx, *event_ids):
    return await c.client.post("/api/v1/events/reject", json={"event_ids": list(event_ids)})


async def complete(c: Ctx, dispatch_id: str):
    return await c.client.post(f"/api/v1/dispatches/{dispatch_id}/complete")


def error(res, status: int, code: str) -> dict:
    assert res.status_code == status, res.text
    body = res.json()["error"]
    assert body["code"] == code
    return body


# ---------- D-01 ----------


def test_confirm_assigns_responder_and_notifies():
    async def fn(c: Ctx, users: Users, sub):
        await require_clean_pool(c, users)
        a = await c.add_event(1, T0 + 1)
        b = await c.add_event(2, T0 + 2)
        res = await dispatch(c, b, a, a)  # 중복은 한 번만
        assert res.status_code == 201, res.text
        body = res.json()
        assert sorted(body["event_ids"]) == sorted([a, b])
        assert body["status"] == "SENT" and body["reviewed_by"] == users.operator["user_id"]
        assert body["reviewed_by_name"] == "관제"
        names = {users.r1["user_id"]: "요원1", users.r2["user_id"]: "요원2"}
        assert body["assignee_name"] == names[body["assignee"]]
        assert body["assignee"] in (users.r1["user_id"], users.r2["user_id"])
        assert body["assigned_at"] == body["sent_at"] and body["completed_at"] is None
        assert body["appearance_status"] is None

        events = drain(sub)
        kinds = [k for k, _ in events]
        assert kinds.count("event.reviewed") == 2 and kinds.count("dispatch.sent") == 1
        assert kinds.index("dispatch.sent") > kinds.index("event.reviewed")

        detail = (await c.get(f"/api/v1/events/{a}")).json()
        assert detail["review"]["status"] == "DISPATCHED"
        assert detail["dispatch"]["assignee"] == body["assignee"]
        assert detail["dispatch"]["assignee_name"] == body["assignee_name"]
        assert detail["review"]["reviewed_by_name"] == "관제"
        sent = [d for k, d in events if k == "dispatch.sent"][0]
        assert (sent["assignee"], sent["assignee_name"]) == (body["assignee"], body["assignee_name"])
        item = next(i for i in (await c.events())["items"] if i["event_id"] == a)
        assert (item["dispatch_id"], item["dispatch_status"]) == (body["dispatch_id"], "SENT")

        # 같은 목록 재시도는 200 + 기존 출동, 알림 없음
        again = await dispatch(c, a, b)
        assert again.status_code == 200 and again.json()["dispatch_id"] == body["dispatch_id"]
        assert drain(sub) == []

    run_dispatch(fn)


def test_confirm_conflicts_and_validation():
    async def fn(c: Ctx, users: Users, sub):
        a = await c.add_event(1, T0 + 1)
        b = await c.add_event(2, T0 + 2)
        first = (await dispatch(c, a)).json()
        e = error(await dispatch(c, a, b), 409, "ALREADY_DISPATCHED")
        assert e["details"] == {"items": [{"event_id": a, "dispatch_id": first["dispatch_id"]}]}
        # 아무것도 저장하지 않음
        assert (await c.get(f"/api/v1/events/{b}")).json()["review"]["status"] == "WAITING"

        missing = str(uuid.uuid4())
        e = error(await dispatch(c, b, missing), 404, "EVENT_NOT_FOUND")
        assert e["details"] == {"event_ids": [missing]}
        error(await dispatch(c), 400, "INVALID_PARAMETER")
        error(await dispatch(c, "not-a-uuid"), 400, "INVALID_PARAMETER")

    run_dispatch(fn)


def test_confirm_without_free_responder_stays_pending_then_assigned_on_complete():
    async def fn(c: Ctx, users: Users, sub):
        await require_clean_pool(c, users)
        a = await c.add_event(1, T0 + 1)
        b = await c.add_event(2, T0 + 2)
        d1 = (await dispatch(c, a)).json()
        assert (d1["status"], d1["assignee"]) == ("SENT", users.r1["user_id"])
        d2 = (await dispatch(c, b)).json()  # 요원 1명이 출동 중
        assert (d2["status"], d2["assignee"], d2["sent_at"]) == ("PENDING", None, None)
        drain(sub)

        users.current = users.r1
        done = await complete(c, d1["dispatch_id"])
        assert done.status_code == 200, done.text
        assert done.json()["status"] == "COMPLETED" and done.json()["completed_at"] is not None
        events = drain(sub)
        kinds = [k for k, _ in events]
        assert kinds[0] == "dispatch.completed"
        sent = [d for k, d in events if k == "dispatch.sent"]
        assert [(s["dispatch_id"], s["assignee"]) for s in sent] == [(d2["dispatch_id"], users.r1["user_id"])]

        # 다시 완료하면 기존 값과 200, 알림 없음
        again = await complete(c, d1["dispatch_id"])
        assert again.status_code == 200 and again.json()["completed_at"] == done.json()["completed_at"]
        assert drain(sub) == []

    run_dispatch(fn, responders=1)


def test_never_assigned_responder_first_then_oldest():
    async def fn(c: Ctx, users: Users, sub):
        await require_clean_pool(c, users)
        e = [await c.add_event(n, T0 + n) for n in range(1, 4)]
        d1 = (await dispatch(c, e[0])).json()
        await asyncio.sleep(0.01)  # 배치 시각(ms)이 같으면 순서를 확인할 수 없음
        d2 = (await dispatch(c, e[1])).json()
        assert {d1["assignee"], d2["assignee"]} == {users.r1["user_id"], users.r2["user_id"]}
        users.current = {"user_id": d1["assignee"], "role": "RESPONDER"}
        await complete(c, d1["dispatch_id"])
        users.current = {"user_id": d2["assignee"], "role": "RESPONDER"}
        await complete(c, d2["dispatch_id"])
        users.current = users.operator
        d3 = (await dispatch(c, e[2])).json()
        assert d3["assignee"] == d1["assignee"]  # 가장 오래 전에 배치된 요원

    run_dispatch(fn)


# ---------- D-02 ----------


def test_reject_all_or_nothing():
    async def fn(c: Ctx, users: Users, sub):
        a = await c.add_event(1, T0 + 1)
        b = await c.add_event(2, T0 + 2)
        old = await c.add_event(3, T0 + 3, reviewed_at=T0 + 10, reviewed_by=None)
        res = await reject(c, a, b, old)
        assert res.status_code == 200, res.text
        items = res.json()["items"]
        assert [i["event_id"] for i in items] == [a, b, old]
        assert items[0]["reviewed_by"] == users.operator["user_id"] and items[0]["review_status"] == "REJECTED"
        assert items[0]["reviewed_by_name"] == "관제"
        assert (items[2]["reviewed_by"], items[2]["reviewed_by_name"], items[2]["reviewed_at"]) == (None, None, T0 + 10)
        reviewed = [d for k, d in drain(sub) if k == "event.reviewed"]
        assert sorted(d["event_id"] for d in reviewed) == sorted([a, b])
        assert all(d["review_status"] == "REJECTED" and d["dispatch_id"] is None for d in reviewed)

        # 전부 이미 출동 안 함이면 기존 결과 200, 알림 없음
        again = await reject(c, a, b)
        assert again.status_code == 200 and again.json()["items"] == items[:2]
        assert drain(sub) == []

        # 출동 확정된 이벤트가 섞이면 409, 아무것도 저장하지 않음
        x = await c.add_event(4, T0 + 4)
        y = await c.add_event(5, T0 + 5)
        await dispatch(c, x)
        e = error(await reject(c, y, x), 409, "ALREADY_REVIEWED")
        assert e["details"] == {"event_ids": [x]}
        assert (await c.get(f"/api/v1/events/{y}")).json()["review"]["status"] == "WAITING"

    run_dispatch(fn)


def test_rejected_event_cannot_be_dispatched():
    async def fn(c: Ctx, users: Users, sub):
        a = await c.add_event(1, T0 + 1)
        b = await c.add_event(2, T0 + 2)
        await reject(c, a)
        drain(sub)
        e = error(await dispatch(c, b, a), 409, "ALREADY_REVIEWED")
        assert e["details"] == {"event_ids": [a]}
        # 아무것도 저장하지 않음
        assert (await c.get(f"/api/v1/events/{a}")).json()["review"]["status"] == "REJECTED"
        assert (await c.get(f"/api/v1/events/{b}")).json()["review"]["status"] == "WAITING"
        assert drain(sub) == []

    run_dispatch(fn)


# ---------- D-03 · D-04 ----------


def test_my_dispatches_list_and_complete_rules():
    async def fn(c: Ctx, users: Users, sub):
        await require_clean_pool(c, users)
        a = await c.add_event(1, T0 + 1, quick_result={"summary": "사람 1명"})
        b = await c.add_event(2, T0 + 2)
        d1 = (await dispatch(c, a)).json()
        d2 = (await dispatch(c, b)).json()
        mine = d1 if d1["assignee"] == users.r1["user_id"] else d2
        other = d2 if mine is d1 else d1

        users.current = users.r1
        body = (await c.get("/api/v1/dispatches")).json()
        assert [i["dispatch_id"] for i in body["items"]] == [mine["dispatch_id"]]
        item = body["items"][0]
        assert (item["status"], item["camera_name"], item["site"]) == ("SENT", "테스트 카메라", "테스트")
        assert item["events"][0]["event_id"] in (a, b) and set(item["events"][0]) == {
            "event_id", "type", "started_at", "appearance",
        }  # fmt: skip

        error(await complete(c, other["dispatch_id"]), 403, "FORBIDDEN")
        error(await complete(c, str(uuid.uuid4())), 404, "DISPATCH_NOT_FOUND")
        error(await complete(c, "nope"), 400, "INVALID_PARAMETER")
        assert (await complete(c, mine["dispatch_id"])).status_code == 200
        assert (await c.client.get("/api/v1/dispatches", params={"status": "SENT"})).json()["items"] == []
        assert len((await c.client.get("/api/v1/dispatches", params={"status": "COMPLETED"})).json()["items"]) == 1

    run_dispatch(fn)


def test_complete_before_sent_is_409():
    async def fn(c: Ctx, users: Users, sub):
        a = await c.add_event(1, T0 + 1)
        d = await c.add_dispatch("PENDING")
        async with c.engine.begin() as conn:
            await conn.execute(update(Dispatch).where(Dispatch.dispatch_id == d).values(assigned_responder_id=users.r1["user_id"]))
            await conn.execute(update(Event).where(Event.event_id == uuid.UUID(a)).values(dispatch_id=d))
        users.current = users.r1
        error(await complete(c, d), 409, "DISPATCH_NOT_SENT")

    run_dispatch(fn)


def test_cursor_pages():
    async def fn(c: Ctx, users: Users, sub):
        await require_clean_pool(c, users)
        ids = []
        for n in range(1, 4):
            e = await c.add_event(n, T0 + n)
            d = (await dispatch(c, e)).json()
            users.current = {"user_id": d["assignee"], "role": "RESPONDER"}
            await complete(c, d["dispatch_id"])
            users.current = users.operator
            ids.append(d["dispatch_id"])
        users.current = users.r1
        mine_all = (await c.get("/api/v1/dispatches")).json()["items"]
        seen, cursor = [], None
        for _ in range(10):
            params = {"size": 1, **({"cursor": cursor} if cursor else {})}
            body = (await c.client.get("/api/v1/dispatches", params=params)).json()
            seen += [i["dispatch_id"] for i in body["items"]]
            cursor = body["next_cursor"]
            if cursor is None:
                break
        assert seen == [i["dispatch_id"] for i in mine_all] and len(seen) >= 1

    run_dispatch(fn)


def test_concurrent_confirms_create_one_dispatch_and_one_assignment():
    async def fn(c: Ctx, users: Users, sub):
        await require_clean_pool(c, users)
        a = await c.add_event(1, T0 + 1)
        same = await asyncio.gather(*[dispatch(c, a) for _ in range(5)])
        assert sorted(r.status_code for r in same) == [200, 200, 200, 200, 201]
        assert len({r.json()["dispatch_id"] for r in same}) == 1

        others = [await c.add_event(n, T0 + n) for n in range(2, 6)]
        res = await asyncio.gather(*[dispatch(c, e) for e in others])
        statuses = sorted(r.json()["status"] for r in res)
        assert statuses == ["PENDING"] * 4  # 요원 1명은 이미 첫 출동에 배치됨
        async with c.engine.connect() as conn:
            busy = await conn.scalar(
                select(func.count()).select_from(Dispatch).where(
                    Dispatch.assigned_responder_id == users.r1["user_id"], Dispatch.dispatch_status == "SENT"
                )
            )
        assert busy == 1

    run_dispatch(fn, responders=1)
