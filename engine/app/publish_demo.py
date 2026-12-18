"""
MQTT 발행 데모 (WBS 3.6 통합 확인용) — 카메라 · 모델 없이 samples 내용으로 MqttPublisher 를 돌린다

1초마다 detections, 5초마다 status online, 15초마다 침입 이벤트 1건(start → update → end)을 발행한다.
이벤트마다 새 event_id 를 쓰고 시각은 지금 시각으로 옮겨서, backend 에 매번 새 행으로 저장된다.

실행 (engine/ 폴더, 호스트 Python + paho-mqtt):
  MQTT_HOST=localhost python -m app.publish_demo --seconds 40      # 40초 뒤 정상 종료 (offline 직접 발행)
  MQTT_HOST=localhost python -m app.publish_demo --crash-after 8   # 8초 뒤 비정상 종료 (브로커가 LWT 발행)

옵션
  --camera       camera_id, 기본 cam1 (backend 에 등록된 카메라여야 저장됨)
  --seconds      이 시간(초) 뒤 정상 종료. 0이면 Ctrl+C 까지
  --crash-after  이 시간(초) 뒤 close() 없이 프로세스를 바로 끝냄 (LWT 확인용)
  --samples      samples 폴더. 기본: 저장소의 docs/interface/samples
"""
import argparse
import copy
import json
import os
import time
import uuid
from pathlib import Path

try:
    from app.mqtt_messages import build_detections, build_event, build_status, snapshot_ref
    from app.mqtt_publisher import MqttPublisher
except ModuleNotFoundError:
    from mqtt_messages import build_detections, build_event, build_status, snapshot_ref
    from mqtt_publisher import MqttPublisher

DEFAULT_SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples"
PUBLISHER_KEYS = ("schema_version", "config_source", "config_version", "snapshot", "frame_objects")
TIME_KEYS = ("entered_at", "started_at", "ts", "ended_at")
EVENT_EVERY_SEC = 15
# 이벤트 주기 안에서 start · update · end 를 보낼 시점(초). samples 의 시각 차이와는 상관없이 데모용으로 정함
EVENT_STEPS = {2: "event_start.json", 7: "event_update.json", 10: "event_end.json"}


def now_ms():
    return round(time.time() * 1000)


def load(samples, name):
    return json.loads((samples / name).read_text(encoding="utf-8"))


def shifted_event(sample, camera_id, event_id, offset_ms):
    """samples 이벤트를 규칙 모듈 출력 형태로 바꾸고 event_id · camera_id · 시각을 바꾼다."""
    event = {k: copy.deepcopy(v) for k, v in sample.items() if k not in PUBLISHER_KEYS}
    event["event_id"] = event_id
    event["camera_id"] = camera_id
    for key in TIME_KEYS:
        if event[key] is not None:
            event[key] += offset_ms
    return event


def main():
    parser = argparse.ArgumentParser(description="MQTT 발행 데모 (samples 기반)")
    parser.add_argument("--camera", default="cam1")
    parser.add_argument("--seconds", type=float, default=0)
    parser.add_argument("--crash-after", type=float, default=0)
    parser.add_argument("--samples", type=Path, default=DEFAULT_SAMPLES)
    args = parser.parse_args()

    cam = args.camera
    det = load(args.samples, "detections.json")
    status = load(args.samples, "status_online.json")
    events = {name: load(args.samples, name) for name in EVENT_STEPS.values()}
    engine_run_id = str(uuid.uuid4())

    pub = MqttPublisher(cam)
    pub.start()
    started = time.monotonic()
    tick = 0
    event_id, offset = None, 0
    try:
        while True:
            elapsed = time.monotonic() - started
            if args.crash_after and elapsed >= args.crash_after:
                print(f"[demo] {args.crash_after:.0f}초: close() 없이 종료 → 브로커가 LWT 를 발행해야 함", flush=True)
                os._exit(1)
            if args.seconds and elapsed >= args.seconds:
                break

            ts = now_ms()
            pub.publish_detections(build_detections(
                camera_id=cam, engine_run_id=engine_run_id, frame_seq=tick, ts=ts, ts_source="ntp",
                recv_ts=ts + 8, infer_ms=det["infer_ms"], width=det["width"], height=det["height"],
                model=det["model"], objects=det["objects"],
            ))

            step = tick % EVENT_EVERY_SEC
            if step in EVENT_STEPS:
                sample = events[EVENT_STEPS[step]]
                if sample["state"] == "start":
                    event_id = str(uuid.uuid4())
                    offset = ts - sample["ts"]  # start 의 ts 가 지금이 되도록 모든 시각을 옮김
                event = shifted_event(sample, cam, event_id, offset)
                is_start = event["state"] == "start"
                pub.publish_event(build_event(
                    event, config_source=sample["config_source"], config_version=sample["config_version"],
                    snapshot=snapshot_ref(cam, event_id, event["started_at"]) if is_start else None,
                    frame_objects=sample["frame_objects"] if is_start else None,
                ))
                print(f"[demo] event {event['state']} seq={event['seq']} event_id={event_id[:8]} "
                      f"connected={pub.connected} queued={pub.queued_events}", flush=True)

            if tick % 5 == 0:
                active = 1 if (event_id and step < 10 and step >= 2) else 0
                pub.publish_status(build_status(**{
                    **{k: v for k, v in status.items() if k != "schema_version"},
                    "camera_id": cam, "ts": ts, "last_frame_ts": ts, "active_events": active,
                    "engine_version": os.getenv("ENGINE_VERSION", "develop"),
                    "last_error": None if pub.connected else "mqtt disconnected",
                }))

            tick += 1
            time.sleep(1)
    except KeyboardInterrupt:
        print("[demo] Ctrl+C", flush=True)
    print(f"[demo] 정상 종료: detections {tick}건 시도, 끊겨서 버린 detections {pub.dropped_detections}건", flush=True)
    pub.close()


if __name__ == "__main__":
    main()
