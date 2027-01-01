"""L-01 관제 라벨 저장·삭제, L-02 라벨 목록 (API 설계서 7.5).

라벨은 별도 테이블이 아니라 events 행의 컬럼이다. 우선순위·관제 판단·출동 상태는 바꾸지 않는다.
"""

import uuid
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.models import Event
from app.snapshots import snapshot_ref
from app.query.events import EventFilters, SortSpec, _cursor_keys, _keyset, _order_by, where_clauses

E = Event.__table__


async def save_label(
    conn: AsyncConnection,
    event_id: uuid.UUID,
    label: str,
    false_positive_type: str | None,
    memo: str | None,
    now: int,
):
    """라벨을 저장(덮어쓰기)하고 알림에 쓸 camera_id·priority를 돌려준다. 이벤트가 없으면 None."""
    stmt = (
        update(E)
        .where(E.c.event_id == event_id)
        .values(
            operator_label=label,
            false_positive_type=false_positive_type,
            label_memo=memo,
            labeled_by=None,  # 로그인(3.27) 전에는 저장자를 알 수 없다
            labeled_at=now,
            updated_at=now,  # E-01 updated_since가 라벨 변경도 찾도록 함께 바꾼다
        )
        .returning(E.c.camera_id, E.c.priority)
    )
    return (await conn.execute(stmt)).first()


async def delete_label(conn: AsyncConnection, event_id: uuid.UUID, now: int):
    """(이벤트가 있는지, 라벨을 지운 행). 라벨이 원래 없었으면 행은 None이고 아무것도 바꾸지 않는다."""
    stmt = (
        update(E)
        .where(E.c.event_id == event_id, E.c.operator_label.is_not(None))
        .values(
            operator_label=None,
            false_positive_type=None,
            label_memo=None,
            labeled_by=None,
            labeled_at=None,
            updated_at=now,
        )
        .returning(E.c.camera_id, E.c.priority)
    )
    row = (await conn.execute(stmt)).first()
    if row is not None:
        return True, row
    found = await conn.scalar(select(E.c.event_id).where(E.c.event_id == event_id))
    return found is not None, None


# ---------- L-02 라벨 목록 ----------

# 발생 시각이 오래된 순. 같은 시각이면 event_id 순이라 페이지를 넘겨도 순서가 유지된다.
LABEL_SORT = SortSpec("labels", (E.c.started_at,), False)


def _to_item(row) -> dict[str, Any]:
    """events 행을 L-02 응답 항목으로 바꾼다."""
    result = row.clip_result if row.clip_status == "DONE" and isinstance(row.clip_result, dict) else {}
    return {
        "event_id": str(row.event_id),
        "camera_id": row.camera_id,
        "type": row.type,
        "started_at": row.started_at,
        "label": row.operator_label,
        "false_positive_type": row.false_positive_type,
        "memo": row.label_memo,
        "labeled_by": row.labeled_by,
        "labeled_at": row.labeled_at,
        "snapshot": snapshot_ref(row.vlm_input),  # {ts, path}. path는 API에서 url로 바꿈
        "bbox": (row.vlm_input or {}).get("bbox"),
        "quick_status": row.quick_status,
        "vlm_is_false_positive": result.get("is_false_positive"),
    }


async def list_labels(
    conn: AsyncConnection,
    f: EventFilters,
    false_positive_types: list[str],
    after: list[Any] | None,
    size: int,
) -> tuple[list[dict[str, Any]], list[Any] | None]:
    """(items, 다음 커서 키 또는 None). f.labels가 비면 라벨이 있는 이벤트만 돌려준다."""
    where = where_clauses(f)
    if not f.labels:
        where.append(E.c.operator_label.is_not(None))
    if false_positive_types:
        where.append(E.c.false_positive_type.in_(false_positive_types))
    if after is not None:
        where.append(_keyset(LABEL_SORT, after))
    stmt = (
        select(
            E.c.event_id,
            E.c.camera_id,
            E.c.type,
            E.c.started_at,
            E.c.operator_label,
            E.c.false_positive_type,
            E.c.label_memo,
            E.c.labeled_by,
            E.c.labeled_at,
            E.c.vlm_input,
            E.c.quick_status,
            E.c.clip_status,
            E.c.clip_result,
        )
        .where(*where)
        .order_by(*_order_by(LABEL_SORT))
        .limit(size + 1)  # 하나 더 읽어 다음 페이지가 있는지 본다
    )
    rows = list(await conn.execute(stmt))
    next_keys = None
    if len(rows) > size:
        rows = rows[:size]
        next_keys = _cursor_keys(LABEL_SORT, rows[-1])
    return [_to_item(r) for r in rows], next_keys
