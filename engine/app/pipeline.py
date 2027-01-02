"""
카메라 1대의 처리 파이프라인 (엔진 연동, WBS 3.11 · 3.12 · 3.30)

수신 프레임(ReceivedFrame) → 탐지 어댑터(FrameInput) → 판정 규칙(FrameOutput) → MQTT 발행
기준: docs/interface/rule_module.md 1장, MQTT 메시지 규격서 v0.9 보완 2.2 · 3.1~3.4 · 4.2

스레드 (engine/README.md "연동 구조")
- 수신 콜백(GStreamer 스트리밍 스레드)은 submit()으로 최신 프레임 1칸에 넣고 바로 돌아간다.
  콜백 안에서 추론하면 스트리밍 스레드가 막혀 appsink drop=true 가 동작하지 않고 위쪽에 패킷이 쌓여 지연이 늘어난다.
- 카메라별 작업 스레드가 1칸에서 꺼내 추론 · 판정 · 발행한다. 밀린 프레임은 덮어써서 버린다(항상 최신 프레임 처리).
- MQTT 콜백은 설정을 별도 큐에 넣는다. 작업 스레드가 프레임 처리 사이에 수신 순서대로 적용한다.
- 어댑터 · RuleEngine 은 작업 스레드만 쓴다(정상 종료 때는 작업 스레드를 멈춘 뒤 메인 스레드가 close_all).
- status 는 GLib 메인 루프의 1초 tick 에서 만든다(프레임이 안 와도 발행되도록).
- self._lock 은 대기 중인 프레임과 설정 · 통계 · 적용 상태를 보호한다. 잡은 채로 발행기 · 어댑터 · RuleEngine 을 부르지 않는다.

이 모듈은 ultralytics · GStreamer 를 import 하지 않는다(어댑터는 밖에서 만들어 넣음) → 모델 없이 단위 테스트 가능.
"""
import json
import os
import threading
import time
from collections import deque
from dataclasses import dataclass

try:
    from app.mqtt_messages import build_detections, build_event, build_status
    from app.roi_config import validate_roi_config
    from app.rules import RuleEngine
except ModuleNotFoundError:  # 컨테이너: app/ 내용이 /app 에 바로 복사됨
    from mqtt_messages import build_detections, build_event, build_status
    from roi_config import validate_roi_config
    from rules import RuleEngine

# status 발행 간격(초). 규격서 2.2 · 3.3 "5초마다 + 상태가 바뀔 때"
STATUS_INTERVAL_SEC = 5
# tick 시각 오차 허용(초). GLib timeout_add_seconds 는 1초 tick 이 조금씩 앞뒤로 밀려서, 5초 경과를 엄격히 비교하면
# 4.99초에서 한 tick 늦어져 6초 간격이 된다(12/12 PC 시험). tick 간격(1초)의 절반까지는 지난 것으로 본다
TICK_TOLERANCE_SEC = 0.5
# fps · 평균값을 계산하는 구간(초). 규격서 3.3 "최근 5초"
STATS_WINDOW_SEC = 5
# 처리 오류 로그 간격(초). rtsp_receiver.py 의 어댑터 오류 로그와 같은 값
ERROR_LOG_INTERVAL_SEC = 5.0


def log(cam_id, msg):
    print(f"[{cam_id}][engine] {msg}", flush=True)


def roi_config_path(camera_id, env=None):
    """카메라의 ROI 설정 파일 경로. cam1 은 ROI_CONFIG_PATH(규격서 3.4), 그 밖은 ROI_CONFIG_PATH_{CAMERA_ID}.

    RTSP_URL / RTSP_URL_CAM{N} 과 같은 규칙. 비어 있으면 None(설정 없음).
    """
    env = os.environ if env is None else env
    name = "ROI_CONFIG_PATH" if camera_id == "cam1" else f"ROI_CONFIG_PATH_{camera_id.upper().replace('-', '_')}"
    return (env.get(name) or "").strip() or None


@dataclass(frozen=True)
class RoiSetup:
    """ROI 설정을 읽은 결과. 설정이 없거나 잘못되면 rule_engine=None, config_source="none"(판정 안 함)."""

    rule_engine: object
    config_source: str
    config_version: int
    error: str = None
    file_config: dict = None  # 시작 시 읽은 원본. 판정용 설정과 분리해 파일 복귀에 사용한다.


def load_roi_setup(camera_id, path):
    """로컬 ROI 설정 파일을 읽어 RuleEngine 을 만든다(규격서 3.4: 엔진 시작 시 1회).

    파일이 없으면(경로 미지정) none. 읽을 수 없거나 형식이 잘못되었거나 camera_id 가 다르면
    무시하고 none + error(status.last_error 에 남김, 규격서 3.4).
    """
    if not path:
        return RoiSetup(None, "none", None)
    try:
        with open(path, encoding="utf-8") as f:
            config = json.load(f)
        validated = validate_roi_config(camera_id, config, source="file")
        rule_engine = RuleEngine(camera_id, validated)
    except Exception as exc:  # 파일 없음 · JSON 오류 · 필수 키 없음 모두 같은 처리
        return RoiSetup(None, "none", None, f"roi config invalid: {path}: {type(exc).__name__}: {exc}")
    return RoiSetup(rule_engine, "file", config["config_version"], file_config=config)


class _Window:
    """최근 STATS_WINDOW_SEC 초 동안의 (시각, 값) 목록. 호출하는 쪽이 잠금을 잡는다."""

    def __init__(self, seconds=STATS_WINDOW_SEC):
        self.seconds = seconds
        self._items = deque()

    def add(self, now, value=None):
        self._items.append((now, value))

    def values(self, now):
        while self._items and now - self._items[0][0] > self.seconds:
            self._items.popleft()
        return [value for _t, value in self._items]


def _avg(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


class CameraPipeline:
    """카메라 1대의 어댑터 · RuleEngine · 발행기를 묶어 프레임마다 처리하고 status 를 만든다."""

    def __init__(self, camera_id, engine_run_id, adapter, publisher, roi_setup, model, engine_version,
                 clock=time.monotonic, wall_ms=None, snapshot_store=None):
        self.camera_id = camera_id
        self.snapshot_store = snapshot_store  # None 이면 근거 프레임을 저장하지 않음(snapshot null)
        self.engine_run_id = str(engine_run_id)
        self.adapter = adapter
        self.publisher = publisher
        self.rule_engine = roi_setup.rule_engine
        self._file_config = roi_setup.file_config
        self._file_error = roi_setup.error  # MQTT 설정을 삭제하면 초기 파일 오류도 다시 드러난다.
        self.config_source = roi_setup.config_source
        self.config_version = roi_setup.config_version
        self.roi_error = roi_setup.error
        if self._file_config is not None:
            self._warn_conf_mismatch(self._file_config)
        self.model = model
        self.engine_version = engine_version
        self._clock = clock
        self._wall_ms = wall_ms or (lambda: round(time.time() * 1000))

        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._pending = None  # 최신 프레임 1칸
        self._pending_configs = deque()  # 삭제와 재설정은 덮어쓰지 않는다.
        self._stopping = False
        self._thread = None

        # 통계 (self._lock)
        self._received = _Window()  # 수신(콜백) 시각
        self._processed = _Window()  # 처리 시각, (infer_ms, delay_ms 또는 None)
        self._last_frame_ts = None  # 마지막으로 받은 프레임 ts (status.last_frame_ts)
        self._active_events = 0
        self._process_error = None  # 처리 오류. 다음 프레임을 정상 처리하면 지움

        # 작업 스레드만 씀 (정상 종료 때는 작업 스레드를 멈춘 뒤 읽음)
        self.last_processed_ts = None
        self.last_processed_ts_source = None
        self._next_error_log = 0.0
        self._suppressed_errors = 0

        # status (GLib 메인 스레드만 씀)
        self._last_status_key = None
        self._last_status_at = None

    def _warn_conf_mismatch(self, config):
        min_conf = config["common"]["min_conf"]
        if self.adapter.conf > min_conf:
            log(self.camera_id, f"[warn] CONF={self.adapter.conf} > min_conf={min_conf} "
                                f"({self.config_source} v{self.config_version}): "
                                "탐지 단계에서 제외된 객체는 ROI 판정에 사용할 수 없습니다.")

    # ---------- 수신 콜백 (스트리밍 스레드) ----------
    def submit(self, frame):
        """최신 프레임 1칸에 넣는다. 작업 스레드가 아직 꺼내지 않은 프레임은 버린다(덮어씀)."""
        now = self._clock()
        with self._cond:
            if self._stopping:
                return
            self._pending = frame
            self._received.add(now)
            self._last_frame_ts = frame.ts
            self._cond.notify()

    def submit_roi_config(self, payload):
        """Paho 네트워크 스레드에서 호출. 첫 프레임 전에도 설정을 받을 수 있다."""
        with self._cond:
            if self._stopping:
                return
            self._pending_configs.append(payload)
            self._cond.notify()

    # ---------- 작업 스레드 ----------
    def start(self):
        self._thread = threading.Thread(target=self._run, name=f"pipeline-{self.camera_id}", daemon=True)
        self._thread.start()

    def stop(self, timeout=None):
        """처리 중인 작업은 끝내고 대기 중인 프레임과 설정은 버린다."""
        with self._cond:
            self._stopping = True
            self._pending = None
            self._pending_configs.clear()
            self._cond.notify()
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self):
        while True:
            with self._cond:
                while self._pending is None and not self._pending_configs and not self._stopping:
                    self._cond.wait()
                if self._stopping:
                    return
                if self._pending_configs:
                    frame = None
                    payload = self._pending_configs.popleft()
                else:
                    frame, self._pending = self._pending, None
            if frame is None:  # b""도 설정 삭제 요청이다.
                try:
                    self._apply_roi_config(payload)
                except Exception as exc:
                    error = f"roi config invalid: {type(exc).__name__}: {exc}"
                    with self._lock:
                        self.roi_error = error
                    log(self.camera_id, f"[warn] ROI 설정 처리 실패: {error}")
                continue
            try:
                self.process(frame)
            except Exception as exc:  # 한 프레임 오류로 작업 스레드가 죽지 않게 함
                self._on_process_error(frame, exc)

    def _apply_roi_config(self, payload):
        """작업 스레드에서만 호출한다. 출처가 바뀌면 이전 버전 번호와 비교하지 않는다."""
        if payload == b"":
            if self.config_source != "mqtt":
                # 잘못된 MQTT 설정만 삭제된 경우 기존 파일 판정과 타이머는 유지한다.
                with self._lock:
                    self.roi_error = self._file_error
                log(self.camera_id, f"ROI 설정 무시: 삭제할 MQTT 설정 없음 ({self.config_source})")
                return
            source = "file" if self._file_config is not None else "none"
            raw = self._file_config
        else:
            source = "mqtt"
            raw = json.loads(payload.decode("utf-8"))

        engine = self.rule_engine
        if source == "none":
            version = None
            ended = engine.close_all(self.last_processed_ts, reason="config_changed")
            engine = None
        else:
            config = validate_roi_config(self.camera_id, raw, source=source)
            version = config["config_version"]
            if source == self.config_source and version <= self.config_version:
                log(self.camera_id, f"ROI 설정 무시: 수신 mqtt v{version} <= 적용 v{self.config_version}")
                return
            if engine is None:
                engine = RuleEngine(self.camera_id, config)
                # none에서 탐지만 하던 동안의 프레임은 새 규칙의 판정 시각이 아니다.
                self.last_processed_ts = self.last_processed_ts_source = None
                ended = []
            else:
                ended = engine.update_config(config, self.last_processed_ts)

        # 종료 이벤트는 교체 전 규칙의 결과다. 발행 중에도 새 규칙과 출처가 어긋나지 않게 한다.
        old_source, old_version = self.config_source, self.config_version
        with self._lock:
            self.rule_engine = engine
            self.config_source = source
            self.config_version = version
            self._active_events = 0
            self.roi_error = self._file_error if source == "none" else None
        log(self.camera_id, f"ROI 설정 적용: {old_source} → {source} (config_version={version})")
        if source != "none":
            self._warn_conf_mismatch(config)
        for event in ended:
            try:
                self.publisher.publish_event(build_event(event, config_source=old_source, config_version=old_version))
            except Exception as exc:  # 이미 적용된 설정을 잘못된 설정으로 보고하지 않는다.
                log(self.camera_id, f"[error] config_changed 종료 발행 실패: {type(exc).__name__}: {exc}")

    def _on_process_error(self, frame, exc):
        with self._lock:
            self._process_error = f"process error: {type(exc).__name__}: {exc}"
        now = self._clock()
        if now >= self._next_error_log:
            log(self.camera_id, f"[error] seq={frame.frame_seq} {type(exc).__name__}: {exc} "
                                f"suppressed={self._suppressed_errors}")
            self._suppressed_errors = 0
            self._next_error_log = now + ERROR_LOG_INTERVAL_SEC
        else:
            self._suppressed_errors += 1

    def process(self, frame):
        """프레임 1개: 탐지 → 판정 → detections 1건 + events 0건 이상 발행. FrameOutput 을 돌려준다."""
        frame_input = self.adapter.process_frame(frame.bgr, frame.frame_seq, frame.ts, frame.ts_source)
        infer_ms = self.adapter.last_infer_ms
        if self.rule_engine is not None:
            out = self.rule_engine.process(frame_input)
            active = self.rule_engine.active_count()
        else:
            # 설정 없음(none): 판정 없이 detections 만 (규격서 3.4). roi_ids 는 빈 목록
            out = {"objects": [dict(o, roi_ids=[]) for o in frame_input["objects"]], "events": []}
            active = 0

        # RuleEngine이 판정을 건너뛴 중복·역순 프레임으로 종료 시각을 되돌리지 않는다.
        if self.last_processed_ts is None or frame.ts > self.last_processed_ts:
            self.last_processed_ts = frame.ts
            self.last_processed_ts_source = frame.ts_source

        self.publisher.publish_detections(build_detections(
            camera_id=self.camera_id, engine_run_id=self.engine_run_id, frame_seq=frame.frame_seq,
            ts=frame.ts, ts_source=frame.ts_source, recv_ts=frame.recv_ts, infer_ms=infer_ms,
            width=frame_input["width"], height=frame_input["height"], model=self.model, objects=out["objects"],
        ))
        for event in out["events"]:
            self._publish_event(event, out["objects"], frame)

        delay_ms = frame.recv_ts - frame.ts if frame.ts_source == "ntp" else None
        now = self._clock()
        with self._lock:
            self._processed.add(now, (infer_ms, delay_ms))
            self._active_events = active
            self._process_error = None
        return out

    def _publish_event(self, event, objects, frame=None):
        is_start = event["state"] == "start"
        snapshot = self._save_snapshot(event, frame) if (is_start and frame is not None) else None
        self.publisher.publish_event(build_event(
            event, config_source=self.config_source, config_version=self.config_version,
            snapshot=snapshot, frame_objects=objects if is_start else None,
        ))

    def _save_snapshot(self, event, frame):
        """start 프레임을 근거 프레임으로 저장한다(규격서 3.2). SNAPSHOT_DIR 이 없거나 저장에 실패하면 None."""
        if self.snapshot_store is None:
            return None
        try:
            return self.snapshot_store.save(self.camera_id, event["event_id"], frame.ts, frame.bgr)
        except Exception as exc:  # 저장 실패로 이벤트 발행을 막지 않는다
            log(self.camera_id, f"[warn] 근거 프레임 저장 실패 event_id={event['event_id']}: {type(exc).__name__}: {exc}")
            return None

    # ---------- status (GLib 메인 스레드) ----------
    def status_message(self, state, receiver_error=None):
        """cctv/{camera_id}/status (규격서 3.3). 최근 STATS_WINDOW_SEC 초 기준."""
        now = self._clock()
        with self._lock:
            received = self._received.values(now)
            processed = self._processed.values(now)
            last_frame_ts = self._last_frame_ts
            active = self._active_events
            config_source = self.config_source
            config_version = self.config_version
            last_error = receiver_error or self._process_error or self.roi_error
        return build_status(
            camera_id=self.camera_id, state=state, ts=self._wall_ms(), last_frame_ts=last_frame_ts,
            fps_in=len(received) / STATS_WINDOW_SEC,
            fps_infer=len(processed) / STATS_WINDOW_SEC,
            delay_ms_avg=_avg([d for _i, d in processed]),
            infer_ms_avg=_avg([i for i, _d in processed]),
            active_events=active, config_source=config_source, config_version=config_version,
            engine_version=self.engine_version, model=self.model,
            last_error=last_error,
        )

    def tick(self, state, receiver_error=None):
        """1초마다 호출. 연결·설정·오류가 바뀌거나 STATUS_INTERVAL_SEC가 지나면 발행한다."""
        now = self._clock()
        due = (self._last_status_at is None
               or now - self._last_status_at >= STATUS_INTERVAL_SEC - TICK_TOLERANCE_SEC)
        message = self.status_message(state, receiver_error)
        key = (state, message["config_source"], message["config_version"], message["last_error"])
        if key == self._last_status_key and not due:
            return None
        self.publisher.publish_status(message)
        self._last_status_key = key
        self._last_status_at = now
        return message

    # ---------- 정상 종료 (메인 스레드, stop() 뒤) ----------
    def close_events(self):
        """진행 중 이벤트를 engine_stop 으로 end 해서 발행한다(규격서 4.2 ①). 발행한 이벤트 목록을 돌려준다.

        ts · ts_source = 이 카메라에서 마지막으로 처리한 프레임 값(12/12 결정). 처리한 프레임이 없으면 진행 중 이벤트도 없음.
        """
        if self.rule_engine is None or self.last_processed_ts is None:
            return []
        events = self.rule_engine.close_all(
            self.last_processed_ts, reason="engine_stop", ts_source=self.last_processed_ts_source
        )
        for event in events:
            self._publish_event(event, None)
        with self._lock:
            self._active_events = self.rule_engine.active_count()
        return events

    def close(self):
        """정상 종료: engine_stop end 발행 → offline 발행 후 접속 종료(pub.close). offline 이 마지막."""
        events = self.close_events()
        if events:
            log(self.camera_id, f"진행 중 이벤트 {len(events)}건을 engine_stop 으로 닫음")
        self.publisher.close()
