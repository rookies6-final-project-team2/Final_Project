"""
MQTT 메시지 만들기 (WBS 3.6)

기준: MQTT 메시지 규격서 v0.9 보완 1.5(형식) · 3.1(detections) · 3.2(events) · 3.3(status), docs/interface/samples/
- 순수 함수만 둔다. 브로커 접속·발행은 mqtt_publisher.py가 맡는다.
- 값이 없으면 키를 빼지 않고 null로 둔다(1.5).
- 소수 자릿수: conf 3자리, *_ms·fps 1자리(1.5), 좌표 4자리(1.3).
"""
import json

SCHEMA_VERSION = "1.0"

# 규칙 모듈 이벤트(rule_module.md 2.2)에 반드시 있어야 하는 키. 엔진 발행부가 붙이는 5개
# (schema_version · config_source · config_version · snapshot · frame_objects)는 여기 없음
EVENT_KEYS = (
    "event_id", "seq", "camera_id", "type", "state", "roi_id", "track_id",
    "entered_at", "started_at", "ts", "ts_source", "ended_at", "duration_ms",
    "end_reason", "bbox", "conf", "rule",
)

def topic(camera_id, kind):
    """토픽 이름. kind는 detections · events · status (규격서 2.2)."""
    return f"cctv/{camera_id}/{kind}"

def to_payload(message):
    """메시지 dict를 UTF-8 JSON bytes로. NaN·Infinity는 JSON이 아니라서 오류로 막는다."""
    return json.dumps(message, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")

def _round(value, ndigits):
    """None은 그대로, 숫자는 ndigits 자리로 반올림."""
    return None if value is None else round(float(value), ndigits)

def _bbox(bbox):
    """정규화 bbox [x1, y1, x2, y2]를 소수 4자리로."""
    return None if bbox is None else [round(float(v), 4) for v in bbox]

def _object(obj):
    """objects[] 항목 1개 (규격서 3.1). roi_ids가 없으면 빈 목록."""
    return {
        "track_id": obj.get("track_id"),
        "class": obj.get("class", "person"),
        "conf": _round(obj["conf"], 3),
        "bbox": _bbox(obj["bbox"]),
        "roi_ids": list(obj.get("roi_ids", [])),
    }

def build_detections(*, camera_id, engine_run_id, frame_seq, ts, ts_source, recv_ts,
                     infer_ms, width, height, model, objects):
    """cctv/{camera_id}/detections (규격서 3.1). 사람이 없어도 objects=[]로 발행한다.

    objects는 규칙 모듈 출력(FrameOutput.objects, roi_ids 포함)을 그대로 넣는다.
    """
    return {
        "schema_version": SCHEMA_VERSION,
        "camera_id": camera_id,
        "engine_run_id": str(engine_run_id),
        "frame_seq": int(frame_seq),
        "ts": int(ts),
        "ts_source": ts_source,
        "recv_ts": int(recv_ts),
        "infer_ms": _round(infer_ms, 1),
        "width": int(width),
        "height": int(height),
        "model": model,
        "objects": [_object(o) for o in objects],
    }

def snapshot_ref(camera_id, event_id, ts):
    """snapshot 필드 {"ts", "path"}. path는 SNAPSHOT_DIR 기준 상대 경로 {camera_id}/{event_id}.jpg (규격서 3.2)."""
    return {"ts": int(ts), "path": f"{camera_id}/{event_id}.jpg"}

def build_event(event, *, config_source, config_version, snapshot=None, frame_objects=None):
    """cctv/{camera_id}/events (규격서 3.2). event는 규칙 모듈 출력(FrameOutput.events 항목 1개).

    snapshot · frame_objects는 start에서만 넣는다. 다른 state에서 넘겨도 null로 바꾼다.
    입력 event는 바꾸지 않는다.
    """
    missing = [k for k in EVENT_KEYS if k not in event]
    if missing:
        raise KeyError(f"규칙 모듈 이벤트에 필요한 키가 없음: {missing}")

    is_start = event["state"] == "start"
    message = {"schema_version": SCHEMA_VERSION}
    for key in EVENT_KEYS:
        message[key] = event[key]
    message["bbox"] = _bbox(event["bbox"])
    message["conf"] = _round(event["conf"], 3)
    message["rule"] = json.loads(json.dumps(event["rule"]))  # 깊은 복사 (규칙 모듈 내부 상태와 분리)
    message["config_source"] = config_source
    message["config_version"] = config_version
    message["snapshot"] = dict(snapshot) if (is_start and snapshot is not None) else None
    message["frame_objects"] = (
        [_object(o) for o in frame_objects] if (is_start and frame_objects is not None) else None
    )
    return message


def build_status(*, camera_id, state, ts, last_frame_ts, fps_in, fps_infer, delay_ms_avg,
                 infer_ms_avg, active_events, config_source, config_version, engine_version,
                 model, last_error=None):
    """cctv/{camera_id}/status (규격서 3.3). state는 online · reconnecting · offline."""
    return {
        "schema_version": SCHEMA_VERSION,
        "camera_id": camera_id,
        "state": state,
        "ts": None if ts is None else int(ts),
        "last_frame_ts": None if last_frame_ts is None else int(last_frame_ts),
        "fps_in": _round(fps_in, 1),
        "fps_infer": _round(fps_infer, 1),
        "delay_ms_avg": _round(delay_ms_avg, 1),
        "infer_ms_avg": _round(infer_ms_avg, 1),
        "active_events": active_events,
        "config_source": config_source,
        "config_version": config_version,
        "engine_version": engine_version,
        "model": model,
        "last_error": last_error,
    }


def offline_payload(camera_id):
    """LWT와 정상 종료 때 쓰는 offline 상태. schema_version · camera_id · state 외 모두 null (규격서 3.3)."""
    return build_status(
        camera_id=camera_id, state="offline", ts=None, last_frame_ts=None, fps_in=None,
        fps_infer=None, delay_ms_avg=None, infer_ms_avg=None, active_events=None,
        config_source=None, config_version=None, engine_version=None, model=None,
    )
