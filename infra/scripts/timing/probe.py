"""
수신 프로브: 엔진과 같은 GStreamer 파이프라인으로 받아 프레임마다 CSV 한 줄을 남긴다.
gst-engine 이미지 안에서 실행 (python3-gi, numpy만 사용).

  docker compose run --rm --no-deps -v ./infra/scripts/timing:/tools -v ./timing_out:/out \
      gst-engine python3 /tools/probe.py --url rtsp://mediamtx:8554/timetest \
      --seconds 200 --out /out/rx_A.csv

CSV 열
  frame_seq   : 프로브가 받은 순번 (재연결해도 이어서 증가)
  pts_ms      : 스트림 내부 상대 시각
  ts_ms       : RTCP SR 기준 NTP 절대시각 (엔진의 ts와 같은 계산). 없으면 빈칸
  ts_source   : ntp | recv
  recv_ms     : appsink에서 꺼낸 직후 time.time()  (엔진 recv_ts와 같은 지점)
  marker_frame, marker_cycle : 화면 표식에서 읽은 원본 프레임 번호·회차 (못 읽으면 빈칸)
  grid        : 4x4 칸 밝기 평균 (--grid 일 때만). 표식이 없는 실물 카메라 녹화본 맞추기용
"""
import argparse
import csv
import os
import sys
import time

import gi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import marker  # noqa: E402

gi.require_version("Gst", "1.0")
from gi.repository import GLib, Gst  # noqa: E402

NTP_UNIX_OFFSET_S = 2208988800

ap = argparse.ArgumentParser()
ap.add_argument("--url", default="rtsp://mediamtx:8554/timetest")
ap.add_argument("--seconds", type=float, default=200)
ap.add_argument("--latency", type=int, default=200)
ap.add_argument("--out", default="/out/rx.csv")
ap.add_argument("--grid", action="store_true", help="실물 카메라(표식 없음): 프레임 지문(grid 열)을 남김")
a = ap.parse_args()

Gst.init(None)
NTP_CAPS = Gst.Caps.from_string("timestamp/x-ntp")
# 엔진(engine/app/rtsp_receiver.py)과 같은 구성: rtspsrc 와 depay 는 pad-added 에서 영상 트랙만 연결
# (실제 카메라 cam2 의 오디오·메타데이터 트랙은 SETUP 하지 않음)
PIPELINE = (
    f'rtspsrc name=src location="{a.url}" latency={a.latency} protocols=tcp '
    "rtph264depay name=depay ! h264parse ! avdec_h264 ! videoconvert ! video/x-raw,format=BGR "
    "! appsink name=sink emit-signals=true max-buffers=1 drop=true sync=false"
)

os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
f = open(a.out, "w", newline="")
w = csv.writer(f)
w.writerow(["frame_seq", "pts_ms", "ts_ms", "ts_source", "recv_ms", "marker_frame", "marker_cycle", "grid"])
state = {"seq": 0, "unread": 0}
deadline = time.time() + a.seconds


def on_new_sample(sink):
    sample = sink.emit("pull-sample")
    if sample is None:
        return Gst.FlowReturn.ERROR
    recv = time.time()
    buf = sample.get_buffer()
    s = sample.get_caps().get_structure(0)
    wd, ht = s.get_value("width"), s.get_value("height")
    meta = buf.get_reference_timestamp_meta(NTP_CAPS)
    ts = None if meta is None else meta.timestamp / Gst.SECOND - NTP_UNIX_OFFSET_S
    ok, info = buf.map(Gst.MapFlags.READ)
    if not ok:
        return Gst.FlowReturn.ERROR
    try:
        import numpy as np
        img = np.ndarray((ht, wd, 3), dtype=np.uint8, buffer=info.data)
        mk = marker.read(img)
        gr = marker.grid(img) if a.grid else ""
    finally:
        buf.unmap(info)
    pts = buf.pts / Gst.MSECOND if buf.pts != Gst.CLOCK_TIME_NONE else ""
    if mk is None:
        state["unread"] += 1
    w.writerow([
        state["seq"], f"{pts:.1f}" if pts != "" else "",
        round(ts * 1000) if ts is not None else "", "ntp" if ts is not None else "recv",
        round(recv * 1000, 1), mk[0] if mk else "", mk[1] if mk else "", gr,
    ])
    state["seq"] += 1
    if state["seq"] % 150 == 0:
        print(f"[probe] {state['seq']}프레임, 표식 못 읽음 {state['unread']}", flush=True)
    return Gst.FlowReturn.OK


def run_once():
    pipe = Gst.parse_launch(PIPELINE)
    src = pipe.get_by_name("src")
    src.set_property("add-reference-timestamp-meta", True)
    depay_sink = pipe.get_by_name("depay").get_static_pad("sink")

    def on_select_stream(_src, _num, caps):
        st = caps.get_structure(0)
        return st.get_string("media") == "video" and (st.get_string("encoding-name") or "").upper() == "H264"

    def on_pad_added(_src, pad):
        caps = pad.get_current_caps() or pad.query_caps(None)
        if caps.get_structure(0).get_string("media") == "video" and not depay_sink.is_linked():
            pad.link(depay_sink)

    src.connect("select-stream", on_select_stream)
    src.connect("pad-added", on_pad_added)
    pipe.get_by_name("sink").connect("new-sample", on_new_sample)
    loop = GLib.MainLoop()
    bus = pipe.get_bus()
    bus.add_signal_watch()

    def on_msg(_b, m):
        if m.type in (Gst.MessageType.ERROR, Gst.MessageType.EOS):
            print(f"[probe] {'ERROR' if m.type == Gst.MessageType.ERROR else 'EOS'}: 재연결", flush=True)
            loop.quit()

    bus.connect("message", on_msg)
    GLib.timeout_add(500, lambda: (loop.quit() if time.time() > deadline else True))
    pipe.set_state(Gst.State.PLAYING)
    try:
        loop.run()
    finally:
        pipe.set_state(Gst.State.NULL)
        bus.remove_signal_watch()


print(f"[probe] {a.url} 수신 {a.seconds}초 → {a.out}", flush=True)
while time.time() < deadline:
    try:
        run_once()
    except Exception as e:  # 시험용이므로 원인만 출력하고 재시도
        print(f"[probe] 오류 {e}", flush=True)
    if time.time() < deadline:
        time.sleep(3)
f.close()
print(f"[probe] 끝. {state['seq']}프레임 기록", flush=True)
