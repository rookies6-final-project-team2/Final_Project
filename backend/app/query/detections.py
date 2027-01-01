"""E-03 이벤트 대상 한 명의 재생 범위 검출 (API 설계서 7.3, DB 설계서 2.2).

1. 재생 범위는 E-02와 같다(entered_at − 10초 ~ (ended_at 또는 started_at) + 10초, app/playback/ranges.py).
2. 대상의 엔진 실행(engine_run_id)을 이벤트 start 프레임으로 찾는다.
   start 의 ts 는 그 프레임의 ts 이므로, 같은 카메라에서 ts = started_at 이고 objects 에 이벤트 track_id 가 있는 프레임이다.
   못 찾으면(검출 만료·미저장) entered_at ~ started_at 사이에서 대상이 있는 가장 가까운 프레임으로 찾는다.
   그래도 없으면 대상을 확정할 수 없으므로 frames 는 비우고 범위 전체를 gap 으로 준다.
3. 그 실행의 프레임만 쓴다. track_id 는 엔진 프로세스 안에서만 유일하므로, 재시작 뒤 같은 번호를 받은 다른 사람은 섞이지 않는다.
   다른 실행이 돌던 시간은 프레임이 없어 gap 이 된다.
4. frame_seq 순으로 읽고, ts 가 이전 프레임보다 크지 않은 프레임(역순·중복 시각)은 버린다.
5. 공백: 범위 시작 ~ 첫 프레임, 프레임 사이 ts 간격이 GAP_MS 초과이거나 frame_seq 가 건너뛴 곳(저장 안 된 프레임), 마지막 프레임 ~ 범위 끝.
   gap 은 [이전 프레임 ts + 1, 다음 프레임 ts) 라서 이전 프레임의 박스는 그 시각까지만 유효하다.
6. step: 공백을 먼저 계산한 뒤 step 번째 프레임만 남긴다. 단, 보임·안 보임이 바뀌는 프레임과 공백 앞뒤 프레임은 항상 남긴다.
E-03 은 Playback 시각 보정을 적용하지 않는다(엔진 ts 기준, 보정은 E-04 에서).
원본이 만료된 뒤 events.target_track 으로 복구하는 것은 S3 클립(#281)에서 붙인다.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.models import DetectionFrame, Event
from app.playback.ranges import Span, event_window

F = DetectionFrame.__table__
E = Event.__table__

# 이 간격보다 길게 프레임이 없으면 검출 공백 (엔진 STALL_SEC 기본 10초보다 짧은 수신 끊김도 잡도록 1초)
GAP_MS = 1000


@dataclass(frozen=True)
class EventTarget:
    event_id: uuid.UUID
    camera_id: str
    track_id: int
    entered_at: int
    started_at: int
    window: Span


async def get_target(conn: AsyncConnection, event_id: uuid.UUID) -> EventTarget | None:
    row = (
        await conn.execute(
            select(E.c.event_id, E.c.camera_id, E.c.track_id, E.c.entered_at, E.c.started_at, E.c.ended_at).where(
                E.c.event_id == event_id
            )
        )
    ).first()
    if row is None:
        return None
    return EventTarget(
        row.event_id, row.camera_id, row.track_id, row.entered_at, row.started_at,
        event_window(row.entered_at, row.started_at, row.ended_at),
    )  # fmt: skip


def _has_track(track_id: int):
    """objects 배열에 track_id 가 같은 객체가 있는가 (JSONB 포함 연산자)."""
    return F.c.objects.contains([{"track_id": int(track_id)}])


async def _target_run(conn: AsyncConnection, t: EventTarget) -> uuid.UUID | None:
    exact = await conn.execute(
        select(F.c.engine_run_id)
        .where(F.c.camera_id == t.camera_id, F.c.ts == t.started_at, _has_track(t.track_id))
        .limit(2)
    )
    runs = list(exact.scalars())
    if len(runs) == 1:
        return runs[0]
    if len(runs) > 1:  # 같은 시각에 두 실행(거의 없음): 대상을 확정할 수 없다
        return None
    near = await conn.execute(
        select(F.c.engine_run_id)
        .where(
            F.c.camera_id == t.camera_id,
            F.c.ts.between(t.entered_at, t.started_at),
            _has_track(t.track_id),
        )
        .order_by(func.abs(F.c.ts - t.started_at), F.c.frame_seq.desc())
        .limit(1)
    )
    return near.scalar()


def _target_object(objects: list, track_id: int) -> dict | None:
    for obj in objects or []:
        if isinstance(obj, dict) and obj.get("track_id") == track_id:
            return obj
    return None


def build_result(t: EventTarget, rows: list, step: int) -> dict[str, Any]:
    """DB 행(frame_seq 순)으로 응답을 만든다. DB 없이 테스트하려고 분리했다."""
    start, end = t.window.start_at, t.window.end_at
    frames: list[dict[str, Any]] = []
    skipped: list[bool] = []  # 이 프레임 앞에서 frame_seq 가 건너뜀(저장 안 된 프레임)
    width = height = None
    last_seq = None
    pending_skip = False
    for r in rows:
        if last_seq is not None and r.frame_seq - last_seq > 1:
            pending_skip = True
        last_seq = r.frame_seq
        if frames and r.ts <= frames[-1]["ts"]:
            continue  # 역순·중복 시각 (frame_seq 연속성은 버린 행도 포함해 본다)
        if width is None:
            width, height = r.width, r.height
        obj = _target_object(r.objects, t.track_id)
        bbox = obj.get("bbox") if obj else None
        frames.append({"ts": r.ts, "bbox": bbox, "conf": obj.get("conf") if obj and bbox is not None else None})
        skipped.append(pending_skip)
        pending_skip = False

    gaps: list[dict[str, int]] = []
    if not frames:
        gaps.append({"start_ts": start, "end_ts": end})
        return {"event_id": str(t.event_id), "width": width, "height": height, "frames": [], "gaps": gaps}

    # gap_after[i]: i 번째 프레임 뒤에 공백이 있음
    gap_after = [False] * len(frames)
    if frames[0]["ts"] - start > GAP_MS:
        gaps.append({"start_ts": start, "end_ts": frames[0]["ts"]})
    for i in range(1, len(frames)):
        prev, cur = frames[i - 1], frames[i]
        if cur["ts"] - prev["ts"] > GAP_MS or skipped[i]:
            gaps.append({"start_ts": prev["ts"] + 1, "end_ts": cur["ts"]})
            gap_after[i - 1] = True
    if end - frames[-1]["ts"] > GAP_MS:
        gaps.append({"start_ts": frames[-1]["ts"] + 1, "end_ts": end})

    if step > 1:
        keep = []
        for i, f in enumerate(frames):
            changed = i > 0 and (f["bbox"] is None) != (frames[i - 1]["bbox"] is None)
            edge = i == 0 or i == len(frames) - 1 or gap_after[i] or (i > 0 and gap_after[i - 1])
            if i % step == 0 or changed or edge:
                keep.append(f)
        frames = keep
    return {"event_id": str(t.event_id), "width": width, "height": height, "frames": frames, "gaps": gaps}


async def get_event_detections(conn: AsyncConnection, event_id: uuid.UUID, step: int) -> dict[str, Any] | None:
    """E-03 응답. 이벤트가 없으면 None (검출이 없어도 이벤트가 있으면 빈 frames)."""
    t = await get_target(conn, event_id)
    if t is None:
        return None
    run = await _target_run(conn, t)
    rows = []
    if run is not None:
        rows = (
            await conn.execute(
                select(F.c.frame_seq, F.c.ts, F.c.width, F.c.height, F.c.objects)
                .where(
                    F.c.camera_id == t.camera_id,
                    F.c.engine_run_id == run,
                    F.c.ts >= t.window.start_at,
                    F.c.ts < t.window.end_at,
                )
                .order_by(F.c.frame_seq)
            )
        ).all()
    return build_result(t, rows, step)
