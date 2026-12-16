"""
GStreamer RTSP 수신 + 프레임별 타임스탬프 추출 (AI 엔진 1차 뼈대)

한 Python 프로세스에서 카메라 여러 대(최대 MAX_CAMERAS 대)를 동시에 수신한다.
카메라마다 파이프라인·프레임 카운터·재연결 상태를 따로 두고, GLib 메인 루프 하나에서 관리한다.
한 카메라가 끊기거나 멈춰도 그 카메라만 정리하고 타이머로 다시 접속하므로 다른 카메라 수신은 이어진다.

파이프라인 (카메라별):
  rtspsrc -(영상 트랙만)-> rtph264depay -> h264parse -> avdec_h264 -> videoconvert
          -> video/x-raw,format=BGR -> appsink

각 프레임마다 출력하는 값 (PRINT_EVERY 간격)
  - 카메라 ID, 누적 프레임 번호, 해상도
  - pts_s     : 스트림 내부 시각(PTS, 초)
  - ntp_unix  : 송출측(RTCP SR) 기준 절대시각 → 녹화 구간·검출 결과 매칭용
  - delay_ms  : 수신 시각 - 송출 절대시각 (지연 시간 비교용)

환경변수
  RTSP_URL        cam1 주소, 기본 rtsp://mediamtx:8554/cam1
  RTSP_URL_CAM2 ~ RTSP_URL_CAM8
                  cam2~cam8 주소 (선택). 값이 있는 카메라만 수신, 모두 비어 있으면 cam1 만.
                  중간 번호가 비어도 건너뛰고 계속 읽는다(예: CAM2 없이 CAM3 만 → cam1 · cam3)
  RTSP_LATENCY_MS 지터버퍼 지연(ms), 기본 200
  PRINT_EVERY     카메라별 N 프레임마다 로그 1줄, 기본 30
  STALL_SEC       이 시간(초) 동안 프레임이 없으면 해당 카메라만 재연결, 기본 10
"""
import os
import signal
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

import gi
import numpy as np

gi.require_version("Gst", "1.0")
gi.require_version("GstVideo", "1.0")
from gi.repository import GLib, Gst, GstVideo  # noqa: E402

# 지터버퍼 최대 대기(ms). 패킷이 빠졌을 때만 이 시간까지 기다리고 정상 패킷은 바로 넘김.
# 200ms: 같은 PC·LAN 환경에서 패킷 재정렬에 충분하면서 지연을 크게 늘리지 않는 값 (실측 수신 지연 약 8ms)
LATENCY_MS = int(os.getenv("RTSP_LATENCY_MS", "200"))
# 로그 출력 간격(프레임). 30: 15fps 영상 기준 2초에 1줄 → 로그가 넘치지 않으면서 수신 상태 확인 가능
PRINT_EVERY = max(1, int(os.getenv("PRINT_EVERY", "30")))
# 재연결 대기(초). 3초: MediaMTX 재시작·카메라 순단 시 접속 시도가 몰리지 않게 하면서 복구를 빠르게 하는 값
RECONNECT_SEC = 3
# 수신 정체 판정(초). 10초: 15fps 기준 150프레임 공백. 연결 직후 첫 프레임까지(키프레임 대기 포함)도 이 안에 들어옴
STALL_SEC = max(3, int(os.getenv("STALL_SEC", "10")))

# 한 엔진 프로세스가 읽는 카메라 수 상한(cam1~cam8). 교육장 cam3 · cam4 를 더해도 여유가 있게 둔 값.
# 실제 수신 대수는 RTSP_URL_CAM{N} 에 값이 있는 만큼이다
MAX_CAMERAS = 8

NTP_UNIX_OFFSET_S = 2208988800  # 1900-01-01 ~ 1970-01-01 초 차이
NTP_CAPS = None  # Gst.init 이후 생성
ENGINE_RUN_ID = str(uuid4())  # 엔진 프로세스의 모든 카메라와 RTSP 재연결에서 공유


@dataclass(frozen=True)
class ReceivedFrame:
    """소비자가 보관할 수 있는 원본 BGR 복사본과 같은 프레임의 UTC epoch ms."""

    camera_id: str
    engine_run_id: str
    frame_seq: int
    bgr: np.ndarray
    width: int
    height: int
    ts: int
    ts_source: str
    recv_ts: int


def ntp_unix_from_buffer(buf):
    """RTCP SR 로 계산된 NTP 기준 절대시각(유닉스 초). 없으면 None."""
    try:
        meta = buf.get_reference_timestamp_meta(NTP_CAPS)
    except Exception:
        return None
    if meta is None or meta.timestamp == Gst.CLOCK_TIME_NONE:
        return None
    return meta.timestamp / Gst.SECOND - NTP_UNIX_OFFSET_S


def log(cam_id, msg):
    print(f"[{cam_id}] {msg}", flush=True)


class CameraReceiver:
    """카메라 1대의 파이프라인과 수신 상태. 시작·정리·재연결을 스스로 관리한다."""

    def __init__(self, cam_id, url, on_frame: Callable[[ReceivedFrame], None] | None = None):
        self.cam_id = cam_id
        self.url = url
        self.on_frame = on_frame
        self.next_adapter_log = 0.0
        self.suppressed_errors = 0
        self.pipeline = None
        self.bus_watch_id = None
        self.reconnect_id = None
        self.frame_count = 0          # 누적 프레임 번호 (재연결해도 이어서 증가)
        self.attempt = 0              # 연속 재연결 시도 횟수 (프레임을 받으면 0으로)
        self.started_mono = 0.0       # 이번 연결 시작 시각
        self.last_frame_mono = 0.0    # 마지막 프레임 수신 시각 (스트리밍 스레드에서 갱신)
        self.got_first_frame = False
        self.last_error = None        # 최근 수신 오류 (status.last_error). 첫 프레임을 받으면 지움

    @property
    def is_receiving(self):
        """이번 연결에서 첫 프레임을 받았고 아직 끊기지 않았으면 True (status online). 메인 루프에서 읽음."""
        return self.pipeline is not None and self.reconnect_id is None and self.got_first_frame

    # ---------- 파이프라인 구성 ----------
    def _build(self):
        # protocols=tcp : Docker/Windows 환경에서 UDP 패킷 손실·방화벽 문제를 피하기 위함
        # max-buffers=1 drop=true : 추론이 느려도 쌓인 프레임을 버리고 항상 최신 프레임만 처리 (지연 누적 방지)
        # sync=false : 재생 시계에 맞춰 기다리지 않고 도착 즉시 처리
        # rtspsrc 와 depay 는 pad-added 에서 영상 트랙만 직접 연결 (실제 카메라의 메타데이터 트랙 무시)
        pipeline = Gst.parse_launch(
            f'rtspsrc name=src location="{self.url}" latency={LATENCY_MS} protocols=tcp '
            "rtph264depay name=depay ! h264parse ! avdec_h264 ! videoconvert "
            "! video/x-raw,format=BGR "
            "! appsink name=sink emit-signals=true max-buffers=1 drop=true sync=false"
        )
        src = pipeline.get_by_name("src")
        # GStreamer 1.22+ : 버퍼에 NTP 기준 타임스탬프 메타 부착
        if src.find_property("add-reference-timestamp-meta") is not None:
            src.set_property("add-reference-timestamp-meta", True)
        else:
            log(self.cam_id, "[warn] add-reference-timestamp-meta 미지원 (GStreamer < 1.22)")

        depay_sink = pipeline.get_by_name("depay").get_static_pad("sink")
        src.connect("select-stream", self._on_select_stream)
        src.connect("pad-added", self._on_pad_added, depay_sink)
        pipeline.get_by_name("sink").connect("new-sample", self._on_new_sample)
        return pipeline

    def _on_select_stream(self, _src, num, caps):
        """SETUP 할 트랙 선택. 영상(H.264)만 받고 오디오·메타데이터 트랙은 요청하지 않음."""
        s = caps.get_structure(0)
        media = s.get_string("media")
        enc = (s.get_string("encoding-name") or "").upper()
        keep = media == "video" and enc == "H264"
        if not keep:
            log(self.cam_id, f"[info] 트랙 {num} 제외 (media={media}, encoding={enc or '-'})")
        return keep

    def _on_pad_added(self, _src, pad, depay_sink):
        caps = pad.get_current_caps() or pad.query_caps(None)
        s = caps.get_structure(0)
        if s.get_string("media") != "video" or depay_sink.is_linked():
            return
        if pad.link(depay_sink) != Gst.PadLinkReturn.OK:
            log(self.cam_id, "[error] 영상 트랙 연결 실패")

    # ---------- 프레임 처리 (스트리밍 스레드) ----------
    def _on_new_sample(self, sink):
        """appsink 에 새 프레임이 오면 numpy BGR 배열로 꺼내고 타임스탬프를 기록."""
        sample = sink.emit("pull-sample")
        if sample is None:
            return Gst.FlowReturn.ERROR

        recv_unix = time.time()
        recv_ts = round(recv_unix * 1000)
        buf = sample.get_buffer()
        ntp_unix = ntp_unix_from_buffer(buf)
        caps = sample.get_caps().get_structure(0)
        w, h = caps.get_value("width"), caps.get_value("height")

        ok, info = buf.map(Gst.MapFlags.READ)
        if not ok:
            return Gst.FlowReturn.ERROR
        try:
            layout = GstVideo.buffer_get_video_meta(buf)
            if layout is None:
                layout = GstVideo.VideoInfo.new_from_caps(sample.get_caps())
            frame = np.ndarray(
                (h, w, 3), dtype=np.uint8, buffer=info.data,
                offset=layout.offset[0], strides=(layout.stride[0], 3, 1),
            ).copy()
        finally:
            buf.unmap(info)

        self.last_frame_mono = time.monotonic()
        frame_seq = self.frame_count  # 카메라별 0부터 시작, 재연결 시에도 유지
        self.frame_count += 1
        if not self.got_first_frame:
            self.got_first_frame = True
            self.attempt = 0
            self.last_error = None
            log(self.cam_id, f"[info] 첫 프레임 수신 {w}x{h} (누적 {self.frame_count})")

        if self.frame_count % PRINT_EVERY == 0:
            pts_s = buf.pts / Gst.SECOND if buf.pts != Gst.CLOCK_TIME_NONE else -1
            if ntp_unix is not None:
                ntp_str = datetime.fromtimestamp(ntp_unix, timezone.utc).isoformat()
                delay_ms = (recv_unix - ntp_unix) * 1000
                extra = f"ntp={ntp_str} delay_ms={delay_ms:.1f}"
            else:
                extra = "ntp=N/A (RTCP SR 수신 전)"
            log(
                self.cam_id,
                f"[frame {self.frame_count}] {w}x{h} pts_s={pts_s:.3f} {extra} "
                f"mean={frame.mean():.1f}",
            )
        if self.on_frame is not None:
            received = ReceivedFrame(
                camera_id=self.cam_id, engine_run_id=ENGINE_RUN_ID, frame_seq=frame_seq,
                bgr=frame, width=w, height=h,
                ts=round(ntp_unix * 1000) if ntp_unix is not None else recv_ts,
                ts_source="ntp" if ntp_unix is not None else "recv",
                recv_ts=recv_ts,
            )
            try:
                self.on_frame(received)
            except Exception as exc:
                now = time.monotonic()
                if now >= self.next_adapter_log:
                    log(self.cam_id, f"[adapter-error] seq={frame_seq} {type(exc).__name__}: {exc} suppressed={self.suppressed_errors}")
                    self.suppressed_errors = 0
                    self.next_adapter_log = now + 5.0
                else:
                    self.suppressed_errors += 1
            else:
                if self.suppressed_errors and time.monotonic() >= self.next_adapter_log:
                    log(self.cam_id, f"[adapter-summary] suppressed={self.suppressed_errors}")
                    self.suppressed_errors = 0
        return Gst.FlowReturn.OK

    # ---------- 시작·정리·재연결 (메인 루프) ----------
    def start(self):
        self.reconnect_id = None
        self.got_first_frame = False
        self.started_mono = time.monotonic()
        try:
            self.pipeline = self._build()
        except Exception as e:
            log(self.cam_id, f"[error] 파이프라인 생성 실패: {e}")
            self.last_error = f"RTSP pipeline build failed: {e}"
            self._schedule_reconnect()
            return False
        bus = self.pipeline.get_bus()
        self.bus_watch_id = bus.add_watch(GLib.PRIORITY_DEFAULT, self._on_bus_message)
        log(self.cam_id, f"[info] 연결 시도: {self.url}")
        self.pipeline.set_state(Gst.State.PLAYING)
        return False  # GLib 타이머에서 호출될 때 반복하지 않음

    def _teardown(self):
        """파이프라인 정리. NULL 전환은 접속 대기 중이면 오래 걸릴 수 있어 별도 스레드에서 수행."""
        if self.bus_watch_id is not None:
            GLib.source_remove(self.bus_watch_id)
            self.bus_watch_id = None
        old, self.pipeline = self.pipeline, None
        if old is not None:
            threading.Thread(target=old.set_state, args=(Gst.State.NULL,), daemon=True).start()

    def _schedule_reconnect(self):
        if self.reconnect_id is not None:
            return
        self.attempt += 1
        log(self.cam_id, f"[info] {RECONNECT_SEC}초 후 재연결 (연속 {self.attempt}회째)")
        self.reconnect_id = GLib.timeout_add_seconds(RECONNECT_SEC, self.start)

    def restart(self, reason):
        log(self.cam_id, f"[warn] 수신 중단: {reason}")
        self.last_error = f"RTSP 수신 중단: {reason}"
        self._teardown()
        self._schedule_reconnect()

    def _on_bus_message(self, _bus, msg):
        """에러·EOS 메시지를 받으면 이 카메라만 정리하고 재연결."""
        t = msg.type
        if t == Gst.MessageType.ERROR:
            err, dbg = msg.parse_error()
            log(self.cam_id, f"[error] {err.message} | {dbg}")
            self.restart(f"에러 {err.message}")
            return False  # 이 버스 감시 종료 (_teardown 에서 이미 제거)
        if t == Gst.MessageType.EOS:
            self.restart("EOS 수신")
            return False
        return True

    def check_stall(self, now):
        """메인 루프 타이머에서 호출. 연결 후·마지막 프레임 후 STALL_SEC 동안 프레임이 없으면 재연결."""
        if self.pipeline is None:
            return
        last = self.last_frame_mono if self.got_first_frame else self.started_mono
        if now - last >= STALL_SEC:
            what = "프레임 수신 정체" if self.got_first_frame else "첫 프레임 미수신"
            self.restart(f"{what} {now - last:.0f}초")

    def stop(self):
        if self.reconnect_id is not None:
            GLib.source_remove(self.reconnect_id)
            self.reconnect_id = None
        if self.bus_watch_id is not None:
            GLib.source_remove(self.bus_watch_id)
            self.bus_watch_id = None
        if self.pipeline is not None:
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None


def camera_sources():
    """환경변수에서 (카메라 ID, 주소) 목록.

    cam1 은 RTSP_URL(기본 rtsp://mediamtx:8554/cam1). RTSP_URL_CAM2~CAM8 중 값이 있는 카메라만 번호 순으로 더한다.
    중간 번호가 비어도 건너뛰고 계속 읽는다. 공백만 있는 값은 없는 것으로 본다.
    """
    cams = [("cam1", os.getenv("RTSP_URL", "rtsp://mediamtx:8554/cam1"))]
    for n in range(2, MAX_CAMERAS + 1):
        url = os.getenv(f"RTSP_URL_CAM{n}", "").strip()
        if url:
            cams.append((f"cam{n}", url))
    return cams


def main(
    on_frame: Callable[[ReceivedFrame], None] | None = None,
    on_tick: Callable[[list, float], None] | None = None,
):
    """GStreamer 초기화 후 카메라별 파이프라인을 공용 메인 루프에서 실행.

    on_tick(receivers, now)은 메인 루프의 1초 타이머에서 불린다(엔진의 status 발행). 프레임이 오지 않아도 불린다.
    종료 신호를 받으면 루프를 끝내고 수신 파이프라인을 모두 정리한 뒤 돌아온다(그 뒤 정리는 호출한 쪽이 함).
    """
    global NTP_CAPS
    Gst.init(None)
    NTP_CAPS = Gst.Caps.from_string("timestamp/x-ntp")
    print(f"[info] GStreamer {Gst.version_string()}", flush=True)

    receivers = [CameraReceiver(cam_id, url, on_frame) for cam_id, url in camera_sources()]
    print(f"[info] 수신 카메라: {', '.join(r.cam_id for r in receivers)}", flush=True)

    loop = GLib.MainLoop()

    def watchdog():
        now = time.monotonic()
        for r in receivers:
            r.check_stall(now)
        if on_tick is not None:
            try:
                on_tick(receivers, now)
            except Exception as exc:  # 타이머가 멈추지 않게 함
                print(f"[error] on_tick {type(exc).__name__}: {exc}", flush=True)
        return True

    def on_signal():
        print("[info] 종료 신호 수신", flush=True)
        loop.quit()
        return False

    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, on_signal)
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGINT, on_signal)
    GLib.timeout_add_seconds(1, watchdog)

    for r in receivers:
        r.start()
    try:
        loop.run()
    finally:
        for r in receivers:
            r.stop()


if __name__ == "__main__":
    main()
