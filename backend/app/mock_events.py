"""W-03 고정 시나리오. E-02에서 목록을 만들어 두 응답이 같은 상태를 보여 준다."""

from app.api.events import EventListItem
from app.ingest.events import review_status_of
from app.mock_media import FRAME_COUNT, TRACKS, frame_ms

COMMON = {"track_lost_ms": 1500, "cooldown_ms": 10000}
LEAVING = {"type": "leaving", "requires": "intrusion", "lookback_ms": 600_000, "schedule": None}
INTRUSION = {"type": "intrusion", "min_ms": 1000, "clear_ms": 2000, "schedule": None}
LOITERING = {"type": "loitering", "dwell_ms": 30000, "clear_ms": 3000, "schedule": None}
FALL = {"type": "fall", "aspect_ratio_min": 1.2, "hold_ms": 2000, "clear_ms": 3000, "schedule": None}
# 시나리오별 ROI, 적용 규칙, 진입 후 발생까지 걸리는 시간.
RULES = {
    "leaving": ("roi-entrance", LEAVING, COMMON["track_lost_ms"]),
    "intrusion": ("roi-store", INTRUSION, INTRUSION["min_ms"]),
    "loitering": ("roi-entrance", LOITERING, LOITERING["dwell_ms"]),
    "fall": ("roi-full", FALL, FALL["hold_ms"]),
}


def _assessment(start, entered, summary, action, false_positive, appearance):
    if not summary:
        return {"status": "PENDING", "attempt": 1, "last_success": None}
    result = {
        "attempt": 1,
        "reason": "initial",
        "start_at": max(entered - 10_000, start - 30_000),
        "end_at": start + 3000,
        "summary": summary,
        "description": summary,
        "action": action,
        "is_false_positive": false_positive,
        "reasons": [summary],
        "dispatch_needed": not false_positive,
        "confidence": 0.92,
        "timeline": [],
        "appearance": appearance,
    }
    return {"status": "DONE", "attempt": 1, "last_success": result}


def _detail(
    event_id,
    kind,
    track_id,
    entered,
    ended,
    *,
    updated,
    quick_summary=None,
    quick_status="PERSON",
    assessment=None,
    action=None,
    false_positive=False,
    reviewed=None,
    dispatch=None,
    appearance=None,
    label=None,
    clip_status="unavailable",
    recording_end=None,
    state=None,
):
    roi_id, rule, delay = RULES[kind]
    started = entered + delay
    review_status = review_status_of(reviewed, dispatch["dispatch_id"] if dispatch else None)
    if kind == "leaving":
        ended = started
    clip_assessment = None
    if kind in ("loitering", "fall"):
        clip_assessment = _assessment(started, entered, assessment, action, false_positive, appearance)
    success = clip_assessment and clip_assessment["last_success"]
    suspected = success["is_false_positive"] if success else quick_status == "NOT_PERSON"

    start = entered - 10_000
    end = (ended if ended is not None else started) + 10_000
    segments, gaps = [], []
    if recording_end is not None:
        clip_status = "ready"
        segments.append({"start_at": start, "end_at": min(end, recording_end)})
        if recording_end < end:
            gaps.append({"start_at": recording_end, "end_at": end})

    return {
        "event_id": event_id,
        "camera_id": "cam1",
        "camera_name": "가상 카메라 1",
        "is_ir": False,
        "track_id": track_id,
        "roi_id": roi_id,
        "type": kind,
        "state": state or ("end" if ended is not None else "start"),
        "rule": {**COMMON, **rule},
        "entered_at": entered,
        "started_at": started,
        "ended_at": ended,
        "end_reason": "instant" if kind == "leaving" else ("condition_cleared" if ended is not None else None),
        "updated_at": updated,
        "priority": "LOW" if suspected else "NORMAL",
        "quick": {
            "status": quick_status,
            "summary": quick_summary,
            "confidence": 0.9 if quick_summary else None,
        },
        "appearance": appearance,
        "clip": {
            "start_at": start,
            "end_at": end,
            "status": clip_status,
            "segments": segments,
            "gaps": gaps,
            "url": None,
        },
        "snapshot": None,
        "clip_assessment": clip_assessment,
        "suspected_false_positive": suspected,
        "review": {
            "status": review_status,
            "reviewed_at": reviewed,
            "reviewed_by": "op-mock-1" if reviewed is not None else None,
            "reviewed_by_name": "관제요원1" if reviewed is not None else None,
        },
        "dispatch": dispatch,
        "operator_label": label,
    }


def _id(number):
    return f"14500000-0000-4000-8000-{number:012d}"


DETECTION_GAP_EVENT = _id(3)


def _intrusions():
    # dataset-test.mp4 (12 fps). 두 대상의 발이 roi-store에 처음 들어온 프레임과
    # 처음 벗어난 프레임. clear_ms는 종료 확정 지연이며 ended_at에는 더하지 않는다.
    clothes = {7: "회색 상의", 8: "검은색 상의"}
    for number, status in enumerate(("WAITING", "REJECTED", "SENT", "COMPLETED"), start=1):
        origin = 1795446000000 + number * 120_000
        reviewed = None if status == "WAITING" else origin + 30_000
        updated = reviewed or origin + 22_000
        dispatch = None
        if status in ("SENT", "COMPLETED"):
            done = status == "COMPLETED"
            updated = origin + (90_000 if done else 32_000)
            dispatch = {
                "dispatch_id": f"dsp-w03-{number}",
                "status": status,
                "event_ids": [_id(number), _id(number + 10)],
                "assignee": "resp-mock-1",
                "assignee_name": "출동요원1",
                "assigned_at": origin + 31_000,
                "sent_at": origin + 32_000,
                "completed_at": updated if done else None,
                "appearance_status": "DONE" if done else "PENDING",
            }
        # 상태 카드용 이벤트는 샘플 영상의 대상·시각·검출을 재사용하지 않는다.
        if status != "SENT":
            for index in range(2 if dispatch else 1):
                entered = origin + 5000 + index * 1000
                yield _detail(
                    _id(number + index * 10),
                    "intrusion",
                    100 + number + index * 10,
                    entered,
                    entered + 12000,
                    updated=updated,
                    reviewed=reviewed,
                    dispatch=dispatch,
                    quick_summary="매장 안쪽으로 사람이 들어옴",
                    appearance=(
                        {"source": "appearance", "description": ("남색 외투", "흰색 상의")[index]}
                        if dispatch
                        else None
                    ),
                )
            continue

        # 같은 출동의 03(A)과 13(B)에만 원본 영상을 연결한다.
        for index, track in enumerate((7, 8)):
            _, first, outside = TRACKS[track]
            clothing = clothes[track]
            yield _detail(
                _id(number + index * 10),
                "intrusion",
                track,
                origin + frame_ms(first),
                origin + frame_ms(outside),
                updated=updated,
                reviewed=reviewed,
                dispatch=dispatch,
                quick_summary=f"{clothing}를 입은 사람이 매장 안쪽으로 이동함",
                recording_end=origin + (frame_ms(outside) + 10_000 if track == 8 else frame_ms(FRAME_COUNT)),
            )


def _samples():
    yield from _intrusions()
    # 01과 같은 대상이 출입구 진입 직후 사라진 예시. 추적 유실 확인 시 즉시 종료한다.
    yield _detail(
        _id(8), "leaving", 101, 1795446150000, None, updated=1795446152000,
        quick_summary="출입구 밖으로 한 사람이 나감",
    )
    # 화면 설계서 W-03의 판정 카드 변형. 해당 장면의 녹화본은 없다.
    yield _detail(
        _id(5),
        "loitering",
        15,
        1795446600000,
        1795446640000,
        updated=1795446643000,
        quick_summary="출입구 앞에 한 사람이 서 있음",
        action="서성임",
        assessment="한 사람이 출입구 앞을 서성이며 매장 안을 들여다봄",
        appearance={"source": "clip", "description": "어두운 외투"},
    )
    yield _detail(
        _id(6),
        "fall",
        16,
        1795446700000,
        1795446720000,
        updated=1795446723000,
        quick_summary="바닥에 사람이 누워 있음",
        action="쓰러짐",
        assessment="매장 바닥에 한 사람이 쓰러진 채 움직이지 않음",
    )
    yield _detail(
        _id(7),
        "fall",
        17,
        1795446800000,
        1795446820000,
        updated=1795446823000,
        quick_summary="바닥에 사람이 누워 있는 것으로 보임",
        false_positive=True,
        assessment="바닥에 놓인 상자를 쓰러진 사람으로 잘못 탐지함",
    )
    # docs/interface/mock/api/events_list.json의 세 ID도 그대로 조회할 수 있다.
    yield _detail(
        "c4e7b913-5a2f-4d86-b0e1-9f3a7c2d8e45",
        "fall",
        12,
        1795445100000,
        None,
        updated=1795445102500,
        quick_status="PENDING",
        clip_status="recording",
    )
    yield _detail(
        "8a2d4e61-3c5f-4b7a-9e12-6f0b1c3d5a77",
        "loitering",
        9,
        1795445040000,
        None,
        updated=1795445075300,
        state="update",
        quick_status="NOT_PERSON",
        quick_summary="출입구 앞 입간판이 사람으로 탐지된 것으로 보임",
        clip_status="recording",
        label={
            "label": "FALSE_POSITIVE",
            "false_positive_type": "other",
            "memo": "입간판",
            "labeled_by": "관제요원1",
            "labeled_at": 1795445075300,
        },
    )
    yield _detail(
        "3f1c2a9e-6b1d-4c3e-9a51-2d7c0f8e4b11",
        "intrusion",
        7,
        1795445016123,
        1795445032500,
        updated=1795445040000,
        reviewed=1795445040000,
        clip_status="expired",
        quick_summary="검은 옷을 입은 사람이 매장 안쪽으로 들어옴",
    )


DETAILS = {event["event_id"]: event for event in _samples()}


def list_item(detail):
    assessment = detail["clip_assessment"] or {}
    success = assessment.get("last_success") or {}
    dispatch = detail["dispatch"] or {}
    return EventListItem.model_validate(
        {
            **detail,
            "quick_status": detail["quick"]["status"],
            "clip_status": assessment.get("status"),
            "review_status": detail["review"]["status"],
            "reviewed_at": detail["review"]["reviewed_at"],
            "dispatch_id": dispatch.get("dispatch_id"),
            "dispatch_status": dispatch.get("status"),
            "dispatch_needed": success.get("dispatch_needed"),
            "operator_label": (detail["operator_label"] or {}).get("label"),
            "summary": success.get("summary") or detail["quick"]["summary"],
        }
    )
