"""rtsp_receiver.camera_sources() 단위 테스트 (수신 카메라 목록, cam3 · cam4 추가).

GStreamer(gi) 없이 돌리려고, gi 를 불러올 수 없는 환경에서는 가짜 모듈을 넣고 rtsp_receiver 를 불러온다.
camera_sources() 는 환경변수만 읽으므로 가짜 gi 로도 결과가 같다.
실행: engine/ 폴더에서 `python -m pytest tests/test_camera_sources.py -q`
"""
import importlib
import sys
import types

import pytest

DEFAULT_CAM1 = "rtsp://mediamtx:8554/cam1"


def _fake_gi():
    gi = types.ModuleType("gi")
    gi.require_version = lambda *_args, **_kw: None
    repo = types.ModuleType("gi.repository")
    repo.GLib = types.SimpleNamespace()
    repo.Gst = types.SimpleNamespace()
    repo.GstVideo = types.SimpleNamespace()
    gi.repository = repo
    return {"gi": gi, "gi.repository": repo}


@pytest.fixture(scope="module")
def rtsp_receiver():
    # yield 가 있는 fixture 라 return 으로 값을 넘기면 pytest 가 "did not yield a value" 오류를 냄 → yield 후 return
    try:
        yield importlib.import_module("app.rtsp_receiver")
        return
    except ImportError:
        pass
    saved = {name: sys.modules.get(name) for name in ("gi", "gi.repository", "app.rtsp_receiver")}
    sys.modules.pop("app.rtsp_receiver", None)
    sys.modules.update(_fake_gi())
    try:
        yield importlib.import_module("app.rtsp_receiver")
    finally:
        for name, mod in saved.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod


@pytest.fixture
def clean_env(monkeypatch, rtsp_receiver):
    monkeypatch.delenv("RTSP_URL", raising=False)
    for n in range(2, rtsp_receiver.MAX_CAMERAS + 1):
        monkeypatch.delenv(f"RTSP_URL_CAM{n}", raising=False)
    return monkeypatch


def test_no_env_gives_cam1_default(rtsp_receiver, clean_env):
    assert rtsp_receiver.camera_sources() == [("cam1", DEFAULT_CAM1)]


def test_cam2_only_keeps_existing_behavior(rtsp_receiver, clean_env):
    clean_env.setenv("RTSP_URL_CAM2", "rtsp://mediamtx:8554/cam2")
    assert rtsp_receiver.camera_sources() == [
        ("cam1", DEFAULT_CAM1),
        ("cam2", "rtsp://mediamtx:8554/cam2"),
    ]


def test_cam2_to_cam4_in_order(rtsp_receiver, clean_env):
    clean_env.setenv("RTSP_URL_CAM4", "rtsp://mediamtx:8554/cam4")
    clean_env.setenv("RTSP_URL_CAM2", "rtsp://mediamtx:8554/cam2")
    clean_env.setenv("RTSP_URL_CAM3", "rtsp://mediamtx:8554/cam3")
    assert rtsp_receiver.camera_sources() == [
        ("cam1", DEFAULT_CAM1),
        ("cam2", "rtsp://mediamtx:8554/cam2"),
        ("cam3", "rtsp://mediamtx:8554/cam3"),
        ("cam4", "rtsp://mediamtx:8554/cam4"),
    ]


def test_gap_is_skipped(rtsp_receiver, clean_env):
    clean_env.setenv("RTSP_URL_CAM3", "rtsp://mediamtx:8554/cam3")
    assert rtsp_receiver.camera_sources() == [
        ("cam1", DEFAULT_CAM1),
        ("cam3", "rtsp://mediamtx:8554/cam3"),
    ]


def test_blank_value_is_ignored(rtsp_receiver, clean_env):
    clean_env.setenv("RTSP_URL_CAM2", "   ")
    clean_env.setenv("RTSP_URL_CAM3", " rtsp://mediamtx:8554/cam3 ")
    assert rtsp_receiver.camera_sources() == [
        ("cam1", DEFAULT_CAM1),
        ("cam3", "rtsp://mediamtx:8554/cam3"),
    ]


def test_cam1_uses_rtsp_url(rtsp_receiver, clean_env):
    clean_env.setenv("RTSP_URL", "rtsp://example:8554/live")
    assert rtsp_receiver.camera_sources() == [("cam1", "rtsp://example:8554/live")]
