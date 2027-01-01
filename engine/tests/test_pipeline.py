"""pipeline.py 단위 테스트. 모델 · GStreamer · 브로커 없이 가짜 어댑터 · 가짜 발행기로 확인한다.

RuleEngine 은 진짜를 쓰고 ROI 설정은 docs/interface/samples/roi_cam1_demo.json(침입 schedule null).
실행: engine/ 폴더에서 `python -m pytest tests/test_pipeline.py -q`
"""
import json
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pytest

from app.pipeline import STATUS_INTERVAL_SEC, CameraPipeline, load_roi_setup, roi_config_path

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples"
DEMO_ROI = SAMPLES / "roi_cam1_demo.json"  # config_version 2, roi-store 침입 schedule null
RUN_ID = "5d0b7c2e-8a41-4f6b-9c3d-2e7f1a6b8c90"
T0 = 1795445016123
IN_STORE = [0.4123, 0.3011, 0.4987, 0.882]  # 기준점이 roi-store · roi-full 안
OUTSIDE = [0.8, 0.1, 0.9, 0.3]  # 기준점 (0.85, 0.3): roi-full 안, roi-store · roi-entrance 밖


@dataclass(frozen=True)
class Frame:
    """rtsp_receiver.ReceivedFrame 과 같은 필드 (gi 없이 쓰려고 따로 둠)."""

    camera_id: str
    engine_run_id: str
    frame_seq: int
    bgr: object
    width: int
    height: int
    ts: int
    ts_source: str
    recv_ts: int


def frame(seq, ts, ts_source="ntp", delay=8, cam="cam1"):
    return Frame(cam, RUN_ID, seq, np.zeros((720, 1280, 3), np.uint8), 1280, 720, ts, ts_source, ts + delay)


class FakeAdapter:
    MODEL_ID = "yolo26s-person-v4"
    conf = 0.10

    def __init__(self, objects_at=None, infer_ms=20.0):
        self.objects_at = objects_at or (lambda ts: [])
        self.last_infer_ms = None
        self.infer_ms = infer_ms
        self.fail = False
        self.calls = []

    def process_frame(self, bgr, frame_seq, ts, ts_source):
        self.calls.append(frame_seq)
        if self.fail:
            raise ValueError("bad frame")
        self.last_infer_ms = self.infer_ms
        height, width = bgr.shape[:2]
        return {"frame_seq": frame_seq, "ts": ts, "ts_source": ts_source, "width": width, "height": height,
                "objects": [dict(o) for o in self.objects_at(ts)]}


class FakePublisher:
    def __init__(self):
        self.calls = []  # (종류, 메시지)

    def publish_detections(self, message):
        self.calls.append(("detections", message))

    def publish_event(self, message):
        self.calls.append(("event", message))

    def publish_status(self, message):
        self.calls.append(("status", message))

    def close(self):
        self.calls.append(("close", None))

    def of(self, kind):
        return [m for k, m in self.calls if k == kind]


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def person(bbox=IN_STORE, track_id=7, conf=0.9):
    return {"track_id": track_id, "class": "person", "conf": conf, "bbox": list(bbox)}


def make(roi_path=DEMO_ROI, objects_at=None, cam="cam1", snapshot_store=None):
    clock = Clock()
    adapter = FakeAdapter(objects_at)
    pub = FakePublisher()
    pipe = CameraPipeline(cam, RUN_ID, adapter, pub, load_roi_setup(cam, roi_path),
                          model=FakeAdapter.MODEL_ID, engine_version="test", clock=clock, wall_ms=lambda: 42,
                          snapshot_store=snapshot_store)
    return pipe, adapter, pub, clock


def play(pipe, start, end, step=500, ts_source="ntp"):
    for seq, ts in enumerate(range(start, end + 1, step)):
        pipe.process(frame(seq, ts, ts_source))


def wait_for(cond, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if cond():
            return True
        time.sleep(0.01)
    return False


# ---------- 프레임 처리 ----------
def test_one_frame_publishes_one_detections():
    pipe, _adapter, pub, _clock = make(objects_at=lambda ts: [person()])
    out = pipe.process(frame(1530, T0))
    det = pub.of("detections")
    assert len(det) == 1 and pub.of("event") == []
    d = det[0]
    assert (d["camera_id"], d["engine_run_id"], d["frame_seq"], d["ts"], d["recv_ts"]) == ("cam1", RUN_ID, 1530, T0, T0 + 8)
    assert (d["ts_source"], d["infer_ms"], d["model"], d["width"], d["height"]) == ("ntp", 20.0, "yolo26s-person-v4", 1280, 720)
    assert d["objects"][0]["roi_ids"] == ["roi-store", "roi-full"]
    assert out["objects"][0]["roi_ids"] == ["roi-store", "roi-full"]


def test_intrusion_events_in_order_and_frame_objects_only_on_start():
    inside_until = T0 + 7000

    def objects_at(ts):
        return [person(IN_STORE if ts <= inside_until else OUTSIDE)]

    pipe, _adapter, pub, _clock = make(objects_at=objects_at)
    play(pipe, T0, T0 + 10000)
    events = pub.of("event")
    assert [e["state"] for e in events] == ["start", "update", "end"]
    assert [e["seq"] for e in events] == [0, 1, 2]
    assert len({e["event_id"] for e in events}) == 1
    start, update, end = events
    assert start["frame_objects"] == [
        {"track_id": 7, "class": "person", "conf": 0.9, "bbox": IN_STORE, "roi_ids": ["roi-store", "roi-full"]}
    ]
    assert update["frame_objects"] is None and end["frame_objects"] is None
    assert all(e["snapshot"] is None for e in events)  # SNAPSHOT_DIR 없음(저장소 없음) → null
    assert {(e["config_source"], e["config_version"]) for e in events} == {("file", 2)}
    assert end["end_reason"] == "condition_cleared"
    # 이벤트는 그 프레임의 detections 뒤에 발행
    kinds = [k for k, _m in pub.calls]
    assert kinds.index("event") > kinds.index("detections")


# ---------- 근거 프레임 (규격서 3.2) ----------
class FakeStore:
    def __init__(self, fail=False):
        self.fail = fail
        self.saved = []

    def save(self, camera_id, event_id, ts, bgr):
        if self.fail:
            raise OSError("disk full")
        self.saved.append((camera_id, event_id, ts, bgr.shape))
        return {"ts": ts, "path": f"{camera_id}/{event_id}.jpg"}


def _intrusion(store):
    def objects_at(ts):
        return [person(IN_STORE if ts <= T0 + 7000 else OUTSIDE)]

    pipe, _adapter, pub, _clock = make(objects_at=objects_at, snapshot_store=store)
    play(pipe, T0, T0 + 10000)
    return pub.of("event")


def test_snapshot_saved_only_on_start_with_start_frame():
    store = FakeStore()
    start, update, end = _intrusion(store)
    assert len(store.saved) == 1
    cam, event_id, ts, shape = store.saved[0]
    assert (cam, event_id, ts, shape) == ("cam1", start["event_id"], start["ts"], (720, 1280, 3))
    assert start["snapshot"] == {"ts": start["ts"], "path": f"cam1/{start['event_id']}.jpg"}
    assert update["snapshot"] is None and end["snapshot"] is None


def test_snapshot_failure_still_publishes_start_with_null():
    start, update, end = _intrusion(FakeStore(fail=True))
    assert start["state"] == "start" and start["snapshot"] is None
    assert start["frame_objects"] is not None


# ---------- ROI 설정 ----------
def test_roi_config_path_env_names():
    env = {"ROI_CONFIG_PATH": "/config/roi/roi_cam1.json", "ROI_CONFIG_PATH_CAM2": " "}
    assert roi_config_path("cam1", env) == "/config/roi/roi_cam1.json"
    assert roi_config_path("cam2", env) is None


def test_camera_without_config_publishes_detections_only():
    pipe, _adapter, pub, _clock = make(roi_path=None, objects_at=lambda ts: [person()])
    play(pipe, T0, T0 + 3000)
    assert pub.of("event") == []
    assert len(pub.of("detections")) == 7
    assert pub.of("detections")[0]["objects"][0]["roi_ids"] == []
    status = pipe.status_message("online")
    assert (status["config_source"], status["config_version"]) == ("none", None)
    assert status["active_events"] == 0 and status["last_error"] is None


@pytest.mark.parametrize("content", ["{broken", json.dumps({"camera_id": "cam1", "config_version": 1})])
def test_invalid_config_is_ignored_with_last_error(tmp_path, content):
    path = tmp_path / "roi.json"
    path.write_text(content, encoding="utf-8")
    pipe, _adapter, pub, _clock = make(roi_path=path, objects_at=lambda ts: [person()])
    play(pipe, T0, T0 + 3000)
    assert pub.of("event") == []
    status = pipe.status_message("online")
    assert status["config_source"] == "none"
    assert status["last_error"].startswith("roi config invalid")


def test_config_for_other_camera_is_ignored():
    setup = load_roi_setup("cam2", DEMO_ROI)  # 파일의 camera_id 는 cam1
    assert setup.rule_engine is None and setup.config_source == "none"
    assert "camera_id" in setup.error


@pytest.mark.parametrize("filename,cam,legacy", [
    ("roi_cam1.json", "cam1", True),
    ("roi_cam1_demo.json", "cam1", True),
    ("roi_cam1_trespass03.json", "cam1", False),
    ("roi_cam2_fall_night.json", "cam2", False),
])
def test_file_config_preserves_original_and_supported_rules(filename, cam, legacy, caplog):
    path = SAMPLES / filename
    original = json.loads(path.read_text(encoding="utf-8"))
    pipe, _, _, _ = make(roi_path=path, cam=cam)
    assert (pipe.config_source, pipe.config_version) == ("file", original["config_version"])
    assert pipe.roi_error is None
    assert ("미지원 규칙 leaving" in caplog.text) == legacy
    assert [rule.TYPE for rule in pipe.rule_engine._rules] == [
        rule["type"] for roi in original["rois"] for rule in roi["rules"] if rule["type"] != "leaving"
    ]
    pipe.rule_engine._rois[0]["polygon"].clear()
    pipe.rule_engine._common["min_conf"] = 1
    assert pipe._file_config == original


def test_invalid_file_does_not_become_fallback(tmp_path):
    config = json.loads(DEMO_ROI.read_text(encoding="utf-8"))
    config["common"]["min_conf"] = True
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    setup = load_roi_setup("cam1", path)
    assert setup.config_source == "none" and setup.file_config is None
    assert "min_conf" in setup.error


# ---------- MQTT ROI 설정 전환 ----------
def roi_payload(version, cam="cam1", empty=False):
    config = json.loads(DEMO_ROI.read_text(encoding="utf-8"))
    config["camera_id"] = cam
    config["config_version"] = version
    # 기본 파일의 미지원 이탈 규칙이 있는 출입구는 제외한다.
    config["rois"] = [] if empty else [roi for roi in config["rois"] if roi["roi_id"] != "roi-entrance"]
    return json.dumps(config).encode()


@pytest.mark.parametrize("cam,filename,version", [
    ("cam1", "roi_cam1_trespass03.json", 4),
    ("cam2", "roi_cam2_fall_night.json", 1),
    ("cam1", None, None),
])
def test_first_mqtt_and_delete_without_frames(cam, filename, version, tmp_path):
    path = None
    if filename:
        path = tmp_path / filename
        path.write_bytes((SAMPLES / filename).read_bytes())
    pipe, adapter, pub, _ = make(roi_path=path, cam=cam)
    if path:
        path.write_bytes(b"broken")  # 복귀할 때 파일을 다시 읽지 않는다.
    pipe.submit_roi_config(roi_payload(1, cam))  # 연결 직후 작업 스레드 시작 전 수신
    pipe.start()
    try:
        assert wait_for(lambda: (pipe.config_source, pipe.config_version) == ("mqtt", 1))
        pipe.submit_roi_config(b"")
        assert wait_for(lambda: pipe.config_source == ("file" if filename else "none"))
    finally:
        pipe.stop(timeout=2)
    assert pipe.config_version == version
    assert (pipe.rule_engine is None) == (filename is None)
    assert adapter.calls == [] and pub.calls == []
    if filename:
        assert pipe.rule_engine._rois == json.loads((SAMPLES / filename).read_text(encoding="utf-8"))["rois"]


def test_switch_and_restore_end_events_with_previous_source_and_version():
    pipe, adapter, pub, _ = make(objects_at=lambda ts: [person()])
    play(pipe, T0, T0 + 1000, ts_source="recv")
    pipe._apply_roi_config(roi_payload(1))
    play(pipe, T0 + 1100, T0 + 2100)
    pipe._apply_roi_config(b"")
    play(pipe, T0 + 2200, T0 + 2700)
    pipe._apply_roi_config(b"")  # 이미 파일 판정 중이면 후보 시간 유지
    play(pipe, T0 + 3200, T0 + 3200)
    events = pub.of("event")
    assert [(e["state"], e["config_source"], e["config_version"]) for e in events] == [
        ("start", "file", 2), ("end", "file", 2),
        ("start", "mqtt", 1), ("end", "mqtt", 1),
        ("start", "file", 2),
    ]
    for start, end in (events[:2], events[2:4]):
        assert end["event_id"] == start["event_id"]
        assert end["end_reason"] == "config_changed"
        assert end["ts"] == end["ended_at"] == start["ts"]
        assert end["ts_source"] == start["ts_source"]
    assert len({e["event_id"] for e in events}) == 3
    assert pipe.adapter is adapter


@pytest.mark.parametrize("types,expected", [
    (["intrusion"], ["intrusion"]),
    (["intrusion", "loitering"], ["intrusion", "loitering"]),
    (["leaving"], []),
    (["loitering", "leaving"], ["loitering"]),
    (["intrusion", "leaving"], ["intrusion"]),
    (["intrusion", "loitering", "leaving"], ["intrusion", "loitering"]),
])
def test_rule_combinations_preserve_file_behavior_after_mqtt_fallback(tmp_path, types, expected):
    config = json.loads(roi_payload(1))
    config["rois"][0]["rules"] = [{"type": kind} for kind in types]
    path = tmp_path / "initial.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    pipe, _, pub, _ = make(roi_path=path, objects_at=lambda ts: [person()])
    initial = "file" if expected else "none"
    assert pipe.config_source == initial
    pipe._apply_roi_config(roi_payload(2, empty=True))
    pipe._apply_roi_config(b"")
    assert pipe.config_source == initial
    # 복귀한 파일의 지원 규칙만 같은 ROI에서 실제로 시작한다. 이탈 단독은 파일 전체 거부.
    play(pipe, T0, T0 + 30000, step=1000)
    starts = [e for e in pub.of("event") if e["state"] == "start"]
    assert [e["type"] for e in starts] == expected
    assert all(e["config_source"] == "file" and e["roi_id"] == "roi-store" for e in starts)


def test_change_after_out_of_order_frame_uses_last_judged_timestamp():
    pipe, _, pub, _ = make(objects_at=lambda ts: [person()])
    play(pipe, T0, T0 + 1000, ts_source="recv")
    pipe.process(frame(3, T0 + 200, ts_source="ntp"))
    pipe._apply_roi_config(roi_payload(1))
    start, end = pub.of("event")
    assert end["ts"] == end["ended_at"] == start["started_at"]
    assert end["ts_source"] == "recv"


def test_invalid_and_replayed_messages_keep_candidate_and_active_event():
    pipe, _, pub, _ = make(objects_at=lambda ts: [person()])
    pipe._apply_roi_config(roi_payload(3))
    play(pipe, T0, T0 + 500)
    pipe.start()
    try:
        for seq, ts in enumerate((T0 + 1000, T0 + 1500), 1):
            for payload in (roi_payload(3, empty=True), roi_payload(2), b"{", b"\xff", b"null",
                            roi_payload(4, "cam2"), DEMO_ROI.read_bytes()):
                pipe.submit_roi_config(payload)
            pipe.submit(frame(seq, ts))
            assert wait_for(lambda: pipe.last_processed_ts == ts)
            assert (pipe.config_source, pipe.config_version) == ("mqtt", 3)
        # 프레임이 멈춰도 더 높은 버전을 반영하고 빈 목록은 mqtt로 유지한다.
        pipe.submit_roi_config(roi_payload(5, empty=True))
        assert wait_for(lambda: pipe.config_version == 5)
    finally:
        pipe.stop(timeout=2)
    assert pipe.config_source == "mqtt"
    out = pipe.process(frame(3, T0 + 2000))
    assert out["objects"][0]["roi_ids"] == []
    start, end = pub.of("event")
    assert start["entered_at"] == T0 and start["started_at"] == T0 + 1000
    assert end["event_id"] == start["event_id"] and end["config_version"] == 3
    assert end["end_reason"] == "config_changed" and end["ts"] == T0 + 1500


def test_delete_without_file_closes_mqtt_event_and_resumes_detections_only():
    pipe, _, pub, _ = make(roi_path=None, objects_at=lambda ts: [person()])
    pipe._apply_roi_config(b"")
    pipe._apply_roi_config(roi_payload(4))
    play(pipe, T0, T0 + 1000)
    pipe._apply_roi_config(b"")
    pipe._apply_roi_config(b"")
    play(pipe, T0 + 1500, T0 + 2500)
    assert (pipe.config_source, pipe.config_version, pipe.rule_engine) == ("none", None, None)
    assert pub.of("detections")[-1]["objects"][0]["roi_ids"] == []
    start, end = pub.of("event")
    assert end["event_id"] == start["event_id"]
    assert (end["end_reason"], end["config_source"], end["config_version"]) == ("config_changed", "mqtt", 4)
    assert pipe.close_events() == []


def test_busy_camera_preserves_config_order_and_does_not_block_other_camera():
    entered, release = threading.Event(), threading.Event()

    def objects_at(ts):
        if ts == T0 + 1000:
            entered.set()
            release.wait(5)
        return [person()]

    pipe, adapter, pub, _ = make(objects_at=objects_at)
    other, _, other_pub, _ = make(roi_path=None, cam="cam2", objects_at=lambda ts: [person()])
    pipe._apply_roi_config(roi_payload(5))
    play(pipe, T0, T0 + 500)
    pipe.start()
    other.start()
    try:
        pipe.submit(frame(2, T0 + 1000))
        assert entered.wait(2)
        # 삭제를 누락하면 v5가 v1을 거부하고, 마지막 오류로 앞 메시지를 덮어도 실패한다.
        pipe.submit_roi_config(b"")
        pipe.submit_roi_config(roi_payload(1, empty=True))
        pipe.submit_roi_config(b"invalid")
        pipe.submit(frame(3, T0 + 1500))
        pipe.submit(frame(4, T0 + 2000))
        other.submit_roi_config(roi_payload(2, "cam2"))
        other.submit(frame(1, T0, cam="cam2"))
        assert wait_for(lambda: other.last_processed_ts == T0)
        assert other_pub.of("detections")[0]["objects"][0]["roi_ids"] == ["roi-store", "roi-full"]
        assert pipe.config_version == 5 and not pub.of("event")
        release.set()
        assert wait_for(lambda: pipe.last_processed_ts == T0 + 2000)
    finally:
        release.set()
        pipe.stop(timeout=2)
        other.stop(timeout=2)
    assert adapter.calls == [0, 1, 2, 4]
    assert (pipe.config_source, pipe.config_version) == ("mqtt", 1)
    assert (other.config_source, other.config_version) == ("mqtt", 2)
    assert pub.of("detections")[-1]["objects"][0]["roi_ids"] == []
    start, end = pub.of("event")
    assert start["config_version"] == end["config_version"] == 5
    assert end["end_reason"] == "config_changed" and end["ts"] == T0 + 1000


@pytest.mark.parametrize("changing", [False, True])
def test_stop_during_frame_or_change_closes_each_event_once(changing, monkeypatch):
    pipe, _, pub, _ = make(objects_at=lambda ts: [person()])
    play(pipe, T0, T0 + 1000)
    entered, release = threading.Event(), threading.Event()
    method = "publish_event" if changing else "publish_detections"
    publish = getattr(pub, method)

    def blocked(message):
        entered.set()
        release.wait(5)
        publish(message)

    monkeypatch.setattr(pub, method, blocked)
    pipe.start()
    try:
        if changing:
            pipe.submit_roi_config(roi_payload(1))
        else:
            pipe.submit(frame(3, T0 + 1500))
        assert entered.wait(2)
        pipe.submit_roi_config(roi_payload(2))
        pipe.stop(timeout=0)  # 처리 중인 작업만 마치고 대기 중인 변경은 취소
        pipe.submit_roi_config(roi_payload(3))
    finally:
        release.set()
        pipe.stop(timeout=2)
    assert not pipe._thread.is_alive()
    pipe.close()
    start, end = pub.of("event")
    assert end["event_id"] == start["event_id"]
    assert end["end_reason"] == ("config_changed" if changing else "engine_stop")
    assert (end["config_source"], end["config_version"]) == ("file", 2)
    assert pipe.config_source == ("mqtt" if changing else "file")
    assert pipe.config_version == (1 if changing else 2)
    assert pub.calls[-1] == ("close", None)


# ---------- status ----------
def test_status_values_over_last_window():
    pipe, _adapter, pub, clock = make(objects_at=lambda ts: [person()])
    for seq in range(10):  # 5초 동안 10프레임 수신, 그중 4프레임 처리 (ntp 3 · recv 1)
        clock.now += 0.5
        f = frame(seq, T0 + seq * 500, ts_source="recv" if seq == 9 else "ntp", delay=10 + seq)
        pipe.submit(f)
        if seq in (6, 7, 8, 9):
            pipe.process(f)
    s = pipe.status_message("online")
    assert (s["state"], s["ts"], s["last_frame_ts"]) == ("online", 42, T0 + 9 * 500)
    assert s["fps_in"] == 2.0 and s["fps_infer"] == 0.8
    assert s["delay_ms_avg"] == 17.0  # (16+17+18)/3, recv 프레임 제외
    assert s["infer_ms_avg"] == 20.0
    assert (s["engine_version"], s["model"], s["config_source"], s["config_version"]) == ("test", "yolo26s-person-v4", "file", 2)
    clock.now += 10  # 창 밖으로 밀려나면 0 · null
    s = pipe.status_message("online")
    assert (s["fps_in"], s["fps_infer"], s["delay_ms_avg"], s["infer_ms_avg"]) == (0.0, 0.0, None, None)


def test_status_every_5s_and_on_state_change():
    pipe, _adapter, pub, clock = make()
    assert pipe.tick("reconnecting")["state"] == "reconnecting"  # 시작 직후 1번
    clock.now += 1
    assert pipe.tick("reconnecting") is None
    clock.now += 1
    assert pipe.tick("online", None)["state"] == "online"  # 상태가 바뀌면 바로
    for _ in range(STATUS_INTERVAL_SEC - 1):
        clock.now += 1
        assert pipe.tick("online") is None
    clock.now += 1
    assert pipe.tick("online") is not None  # 5초마다
    clock.now += 1
    msg = pipe.tick("reconnecting", "RTSP 수신 중단: EOS 수신")
    assert msg["last_error"] == "RTSP 수신 중단: EOS 수신"
    assert [m["state"] for m in pub.of("status")] == ["reconnecting", "online", "online", "reconnecting"]


def test_active_events_in_status():
    pipe, _adapter, _pub, _clock = make(objects_at=lambda ts: [person()])
    play(pipe, T0, T0 + 2000)
    assert pipe.status_message("online")["active_events"] == 1


def test_roi_status_on_next_tick_then_every_five_seconds(capsys):
    pipe, _, pub, clock = make(objects_at=lambda ts: [person()])
    play(pipe, T0, T0 + 1000)
    assert pipe.tick("online")["active_events"] == 1
    for payload, source, version in [
        (roi_payload(2), "mqtt", 2),  # 파일과 버전 번호가 같아도 출처는 바뀐다.
        (roi_payload(3, empty=True), "mqtt", 3),
        (b"", "file", 2),
    ]:
        before = len(pub.of("status"))
        pipe._apply_roi_config(payload)
        assert len(pub.of("status")) == before
        clock.now += 1
        msg = pipe.tick("online")
        assert (msg["config_source"], msg["config_version"], msg["active_events"]) == (source, version, 0)
        assert msg["last_error"] is None
    for _ in range(4):
        clock.now += 1
        assert pipe.tick("online") is None
    clock.now += 1
    assert pipe.tick("online") is not None
    assert len(pub.of("status")) == 5
    assert "ROI 설정 적용" in capsys.readouterr().out


def test_status_keeps_one_snapshot_if_config_changes_while_building_message():
    pipe, _, _, clock = make(objects_at=lambda ts: [person()])
    play(pipe, T0, T0 + 1000)

    # 통계를 읽은 뒤 메시지 시각을 채우는 순간에 설정 교체가 끝나는 상황을 재현한다.
    def switch_config():
        pipe._apply_roi_config(roi_payload(1))
        return 42

    pipe._wall_ms = switch_config
    before = pipe.tick("online")
    assert (before["config_source"], before["config_version"], before["active_events"]) == ("file", 2, 1)
    pipe._wall_ms = lambda: 43
    clock.now += 1
    after = pipe.tick("online")
    assert (after["config_source"], after["config_version"], after["active_events"]) == ("mqtt", 1, 0)


@pytest.mark.parametrize("payload,reason", [
    (b"{", "JSONDecodeError"),
    (b"\xff", "UnicodeDecodeError"),
    (roi_payload(4, "cam2"), "camera_id"),
    (DEMO_ROI.read_bytes(), "leaving"),
], ids=["json", "utf8", "wrong_camera", "unsupported_rule"])
def test_roi_error_retains_active_config_until_recovery(payload, reason, capsys):
    pipe, _, pub, clock = make(objects_at=lambda ts: [person()])
    pipe._apply_roi_config(roi_payload(3))
    play(pipe, T0, T0 + 1000)
    assert pipe.tick("online")["last_error"] is None
    pipe.start()
    try:
        pipe.submit_roi_config(payload)
        assert wait_for(lambda: pipe.roi_error is not None)
        clock.now += 1
        failed = pipe.tick("online")
        assert reason in failed["last_error"]
        assert (failed["config_source"], failed["config_version"], failed["active_events"]) == ("mqtt", 3, 1)
        # 재전송·구버전은 복구로 보지 않고 진행 중인 판정도 건드리지 않는다.
        pipe.submit_roi_config(roi_payload(3))
        pipe.submit_roi_config(roi_payload(2))
        pipe.submit(frame(3, T0 + 1500))
        assert wait_for(lambda: pipe.last_processed_ts == T0 + 1500)
        clock.now += 1
        assert pipe.tick("online") is None
        assert pipe.roi_error == failed["last_error"]
        assert len(pub.of("event")) == 1
        pipe.submit_roi_config(roi_payload(4))
        assert wait_for(lambda: pipe.roi_error is None)
        clock.now += 1
        recovered = pipe.tick("online")
        assert recovered["last_error"] is None and recovered["config_version"] == 4
        assert recovered["active_events"] == 0
    finally:
        pipe.stop(timeout=2)
    logs = capsys.readouterr().out
    assert "ROI 설정 처리 실패" in logs and "ROI 설정 무시" in logs


def test_roi_error_priority_and_file_recovery():
    pipe, adapter, _, clock = make()
    pipe.start()
    try:
        pipe.submit_roi_config(b"{")
        assert wait_for(lambda: pipe.roi_error is not None)
        adapter.fail = True
        pipe.submit(frame(1, T0))
        assert wait_for(lambda: (pipe.status_message("online")["last_error"] or "").startswith("process error"))
        assert pipe.tick("online", "RTSP error")["last_error"] == "RTSP error"
        clock.now += 1
        assert "bad frame" in pipe.tick("online")["last_error"]
        adapter.fail = False
        pipe.submit(frame(2, T0 + 100))
        assert wait_for(lambda: pipe.status_message("online")["last_error"] == pipe.roi_error)
        clock.now += 1
        assert "JSONDecodeError" in pipe.tick("online")["last_error"]
        pipe.submit_roi_config(b"")  # 잘못된 MQTT 설정 삭제. 파일 판정은 그대로 유지
        assert wait_for(lambda: pipe.roi_error is None)
        clock.now += 1
        assert pipe.tick("online")["last_error"] is None
    finally:
        pipe.stop(timeout=2)


def test_invalid_initial_file_error_only_returns_when_mqtt_removed(tmp_path):
    path = tmp_path / "invalid.json"
    path.write_bytes(b"{")
    pipe, _, _, clock = make(roi_path=path)
    initial = pipe.tick("reconnecting")["last_error"]
    assert initial.startswith("roi config invalid")
    pipe._apply_roi_config(roi_payload(1))
    clock.now += 1
    assert pipe.tick("reconnecting")["last_error"] is None
    pipe._apply_roi_config(b"")
    clock.now += 1
    msg = pipe.tick("reconnecting")
    assert (msg["config_source"], msg["config_version"], msg["last_error"]) == ("none", None, initial)


def test_end_publish_failure_does_not_report_invalid_config(monkeypatch, capsys):
    pipe, _, pub, _ = make(objects_at=lambda ts: [person()])
    play(pipe, T0, T0 + 1000)

    def fail(message):
        raise OSError("event log unavailable")

    monkeypatch.setattr(pub, "publish_event", fail)
    pipe.submit_roi_config(roi_payload(1))
    pipe.start()
    try:
        assert wait_for(lambda: pipe.config_source == "mqtt")
    finally:
        pipe.stop(timeout=2)
    assert "config_changed 종료 발행 실패" in capsys.readouterr().out
    msg = pipe.tick("online")
    assert (msg["config_version"], msg["active_events"], msg["last_error"]) == (1, 0, None)


@pytest.mark.parametrize("conf, warn", [(0.05, False), (0.10, False), (0.25, True)])
def test_detection_conf_warning_on_file_mqtt_and_restore(conf, warn, monkeypatch, capsys):
    monkeypatch.setattr(FakeAdapter, "conf", conf)
    pipe, adapter, _, _ = make()
    for payload, source in [(None, "file"), (roi_payload(1), "mqtt"), (b"", "file")]:
        if payload is not None:
            pipe._apply_roi_config(payload)
        logs = capsys.readouterr().out
        assert ("[warn] CONF" in logs) == warn
        if warn:
            assert "CONF=0.25" in logs and "min_conf=0.1" in logs and source in logs
        assert pipe.status_message("online")["last_error"] is None
        assert adapter.conf == conf and pipe.rule_engine._common["min_conf"] == 0.10


def test_warning_uses_applied_camera_config_only(capsys):
    pipe, _, _, _ = make(roi_path=None)
    config = json.loads(roi_payload(1))
    config["common"]["min_conf"] = 0.05
    payload = json.dumps(config).encode()
    pipe._apply_roi_config(payload)
    assert "min_conf=0.05" in capsys.readouterr().out
    pipe._apply_roi_config(payload)  # 중복
    pipe._apply_roi_config(roi_payload(2))
    pipe._apply_roi_config(b"")
    assert "[warn] CONF" not in capsys.readouterr().out


# ---------- 정상 종료 ----------
def test_close_ends_active_events_with_engine_stop_before_offline():
    pipe, _adapter, pub, _clock = make(objects_at=lambda ts: [person()])
    play(pipe, T0, T0 + 3000, ts_source="recv")
    pipe.close()
    end = pub.of("event")[-1]
    assert (end["state"], end["end_reason"]) == ("end", "engine_stop")
    assert end["ts"] == end["ended_at"] == T0 + 3000  # 마지막으로 처리한 프레임
    assert end["ts_source"] == "recv"
    assert end["frame_objects"] is None and end["snapshot"] is None
    assert pub.calls[-1] == ("close", None)  # offline(close)이 마지막
    assert pipe.status_message("online")["active_events"] == 0


def test_close_without_frames_only_closes_publisher():
    pipe, _adapter, pub, _clock = make()
    pipe.close()
    assert pub.calls == [("close", None)]


# ---------- 작업 스레드 ----------
def test_worker_processes_only_latest_frame():
    pipe, adapter, pub, _clock = make()
    pipe.submit(frame(1, T0))
    pipe.submit(frame(2, T0 + 100))  # 아직 꺼내지 않은 1번은 버림
    pipe.start()
    try:
        assert wait_for(lambda: len(pub.of("detections")) == 1)
    finally:
        pipe.stop(timeout=2)
    assert adapter.calls == [2]
    assert pipe.status_message("online")["fps_in"] == 2 / 5  # 받은 건 2프레임


def test_worker_survives_adapter_error():
    pipe, adapter, pub, _clock = make()
    pipe.start()
    try:
        adapter.fail = True
        pipe.submit(frame(1, T0))
        assert wait_for(lambda: adapter.calls == [1])
        assert wait_for(lambda: (pipe.status_message("online")["last_error"] or "").startswith("process error"))
        adapter.fail = False
        pipe.submit(frame(2, T0 + 100))
        assert wait_for(lambda: len(pub.of("detections")) == 1)
        assert wait_for(lambda: pipe.status_message("online")["last_error"] is None)
    finally:
        pipe.stop(timeout=2)
    assert not pipe._thread.is_alive()


def test_status_not_delayed_by_tick_jitter():
    """1초 tick 이 조금 일찍 와도(4.9초) 한 tick 늦어져 6초 간격이 되지 않는다."""
    pipe, _adapter, pub, clock = make()
    pipe.tick("online")
    for _ in range(4):
        clock.now += 0.98
        assert pipe.tick("online") is None
    clock.now += 0.98  # 마지막 발행 뒤 4.9초
    assert pipe.tick("online") is not None
    assert len(pub.of("status")) == 2


def test_trespass03_demo_roi_loads():
    """시연 영상용 ROI(roi_cam1_trespass03.json): 대문 앞은 배회만, 대문 문턱은 침입만, 골목 행인은 어느 쪽도 아니다.
    발 위치는 12/14 시연 영상 프레임에서 잰 값(대문 앞 서성임 63초·80초, 대문을 열고 들어가는 135.6초)."""
    setup = load_roi_setup("cam1", SAMPLES / "roi_cam1_trespass03.json")
    assert setup.rule_engine is not None and setup.config_source == "file" and setup.config_version == 4
    front_near_door = [0.585, 0.40, 0.629, 0.614]  # 63초, 대문 옆에 서 있음. 기준점 (0.607, 0.614)
    front = [0.62, 0.40, 0.68, 0.602]  # 80초, 대문 앞 서성임. 기준점 (0.65, 0.602)
    door = [0.57, 0.38, 0.616, 0.571]  # 135.6초, 대문을 열고 들어감. 기준점 (0.593, 0.571)
    alley = [0.30, 0.10, 0.34, 0.27]  # 18초 무렵 골목 행인, 기준점 (0.32, 0.27)
    out = setup.rule_engine.process({"ts": 1000, "ts_source": "ntp", "width": 1280, "height": 720, "objects": [
        {"track_id": 1, "class": "person", "conf": 0.9, "bbox": front_near_door},
        {"track_id": 2, "class": "person", "conf": 0.9, "bbox": front},
        {"track_id": 3, "class": "person", "conf": 0.9, "bbox": door},
        {"track_id": 4, "class": "person", "conf": 0.9, "bbox": alley},
    ]})
    roi_ids = {o["track_id"]: o["roi_ids"] for o in out["objects"]}
    assert roi_ids[1] == ["roi-front", "roi-full"] and roi_ids[2] == ["roi-front", "roi-full"]
    assert roi_ids[3] == ["roi-front", "roi-door", "roi-full"] and roi_ids[4] == ["roi-full"]


def test_cam2_fall_night_demo_roi_loads():
    """cam2 시연 영상용 ROI(roi_cam2_fall_night.json)가 cam2에서 읽히고, 누운 사람이 2초 넘게 이어지면 fall start."""
    setup = load_roi_setup("cam2", SAMPLES / "roi_cam2_fall_night.json")
    assert setup.rule_engine is not None and setup.config_source == "file" and setup.config_version == 1
    lying = [0.40, 0.55, 0.52, 0.62]  # 1280x720 기준 가로 153.6px · 세로 50.4px, 비율 약 3.0
    starts = []
    for i in range(0, 31):  # 15fps, 0~2000ms
        out = setup.rule_engine.process({"ts": 1000 + i * 1000 // 15, "ts_source": "ntp", "width": 1280, "height": 720,
                                         "objects": [{"track_id": 1, "class": "person", "conf": 0.9, "bbox": lying}]})
        starts += [e for e in out.get("events", []) if e["type"] == "fall" and e["state"] == "start"]
    assert len(starts) == 1 and starts[0]["roi_id"] == "roi-full"
