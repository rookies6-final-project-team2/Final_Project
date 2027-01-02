"""실제 가중치와 GPU 없이 카메라별 탐지 임계값과 엔진 시작 동작을 검증한다."""
import importlib
import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, Mock

import numpy as np
import pytest

import app


def _model(_path):
    """카메라마다 호출을 따로 기록하고 탐지 결과가 없는 모델을 반환한다."""
    boxes = MagicMock()
    boxes.xyxy.tolist.return_value = []
    boxes.conf.tolist.return_value = []
    model = Mock()
    model.predict.return_value = [SimpleNamespace(boxes=boxes)]
    return model


@pytest.fixture
def engine(monkeypatch):
    """외부 모듈만 대체하고 실제 어댑터와 진입점을 새로 불러온다."""
    monkeypatch.setenv("MODEL_PATH", __file__)  # 진입점의 파일 존재 검사만 통과
    for key in ("DETECTION_CONF", "DETECTION_CONF_OVERRIDES", "ROI_CONFIG_PATH", "ROI_CONFIG_PATH_CAM2"):
        monkeypatch.delenv(key, raising=False)

    for name in ("ultralytics", "ultralytics.trackers", "ultralytics.trackers.byte_tracker",
                 "ultralytics.utils", "ultralytics.utils.checks"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    sys.modules["ultralytics"].YOLO = Mock(side_effect=_model)
    tracker = Mock()
    tracker.update.return_value = []
    sys.modules["ultralytics.trackers.byte_tracker"].BYTETracker = Mock(return_value=tracker)
    sys.modules["ultralytics.utils"].YAML = Mock()
    sys.modules["ultralytics.utils"].YAML.load.return_value = {}
    sys.modules["ultralytics.utils"].IterableSimpleNamespace = SimpleNamespace
    sys.modules["ultralytics.utils.checks"].check_yaml = lambda path: path

    receiver = ModuleType("app.rtsp_receiver")
    receiver.ENGINE_RUN_ID = "test"
    receiver.camera_sources = lambda: [("cam1", ""), ("cam2", "")]
    monkeypatch.setitem(sys.modules, "app.rtsp_receiver", receiver)
    monkeypatch.setattr(app, "rtsp_receiver", receiver, raising=False)
    monkeypatch.setitem(sys.modules, "app.mqtt_publisher", SimpleNamespace(MqttPublisher=Mock()))

    # 새로 import한 항목을 먼저 지워야 monkeypatch가 기존 모듈과 패키지 속성을 복원한다.
    names = ("detection_adapter", "engine_main")
    for name in names:
        monkeypatch.delitem(sys.modules, f"app.{name}", raising=False)
        monkeypatch.delattr(app, name, raising=False)
    try:
        yield importlib.import_module("app.engine_main")
    finally:
        for name in names:
            sys.modules.pop(f"app.{name}", None)
            vars(app).pop(name, None)


def _predict_conf(adapter):
    """빈 프레임을 처리한 뒤 모델에 전달된 conf를 읽는다."""
    adapter.process_frame(np.zeros((8, 8, 3), dtype=np.uint8), 1, 0, "pts")
    return adapter.model.predict.call_args.kwargs["conf"]


@pytest.mark.parametrize("common, overrides, expected", [
    ("", "", 0.10),
    ("  ", "  ", 0.10),
    ("0.10", "{}", 0.10),
    ("0", "{}", 0),
    ("1", "{}", 1),
    ("0.3", '{"gate-1": 0}', 0),
    ("0.3", '{"gate-1": 1}', 1),
    ("0.3", '{"gate-2": 0.7}', 0.3),
])
def test_predict_conf(engine, monkeypatch, common, overrides, expected):
    """빈 설정, 카메라별 우선순위와 양쪽 경계값을 확인한다."""
    monkeypatch.setenv("DETECTION_CONF", common)
    monkeypatch.setenv("DETECTION_CONF_OVERRIDES", overrides)
    assert _predict_conf(engine.DetectionAdapter("gate-1")) == expected


@pytest.mark.parametrize("configured", [False, True])
def test_camera_conf_matches_startup_log(engine, monkeypatch, capsys, configured):
    """생성 시 정한 카메라별 값이 시작 로그와 이후 추론에서 일치해야 한다."""
    expected = {"cam1": 0.10, "cam2": 0.10}
    if configured:
        monkeypatch.setenv("DETECTION_CONF", "0.25")
        monkeypatch.setenv("DETECTION_CONF_OVERRIDES", '{"cam1": 0.45}')
        expected = {"cam1": 0.45, "cam2": 0.25}

    pipelines = engine.build_pipelines("test")
    logs = capsys.readouterr().out.splitlines()
    monkeypatch.setenv("DETECTION_CONF", "0.9")
    monkeypatch.setenv("DETECTION_CONF_OVERRIDES", "{}")
    for camera_id, conf in expected.items():
        actual = _predict_conf(pipelines[camera_id].adapter)
        assert actual == conf
        assert any(line.startswith(f"[{camera_id}]") and line.endswith(f" conf={actual}") for line in logs)


def _assert_startup_error(engine, capsys, reason):
    """모델 로드 전에 원인을 알리고 종료 코드 1을 반환해야 한다."""
    assert engine.main() == 1
    assert reason in capsys.readouterr().out
    sys.modules["ultralytics"].YOLO.assert_not_called()


@pytest.mark.parametrize("value", ["bad", "-0.1", "1.1", "NaN", "inf", "-inf"])
def test_invalid_common_conf(engine, monkeypatch, capsys, value):
    """카메라별 값이 있어도 공통값을 검증한다."""
    monkeypatch.setenv("DETECTION_CONF", value)
    monkeypatch.setenv("DETECTION_CONF_OVERRIDES", '{"cam1": 0.2}')
    reason = "숫자" if value == "bad" else "0~1"
    _assert_startup_error(engine, capsys, f"DETECTION_CONF는 {reason}")


@pytest.mark.parametrize("overrides, reason", [
    ("{", " JSON 형식 오류"),
    ("[]", "는 카메라별 값을 담은 JSON 객체"),
    ('{"": 0.2}', " 카메라 ID 형식 오류"),
    ('{"Cam1": 0.2}', " 카메라 ID 형식 오류"),
    ('{"cam_1": 0.2}', " 카메라 ID 형식 오류"),
])
def test_invalid_override_format(engine, monkeypatch, capsys, overrides, reason):
    """JSON 형식, 최상위 객체와 카메라 ID 오류를 구분한다."""
    monkeypatch.setenv("DETECTION_CONF_OVERRIDES", overrides)
    _assert_startup_error(engine, capsys, f"DETECTION_CONF_OVERRIDES{reason}")


@pytest.mark.parametrize("value", [
    '"0.3"', "true", "false", "null", "-0.1", "1.1", "NaN", "Infinity", "-Infinity", "1e999",
])
def test_invalid_unused_camera_conf(engine, monkeypatch, capsys, value):
    """사용하지 않는 카메라도 유한한 0~1 범위의 JSON 숫자만 허용한다."""
    monkeypatch.setenv("DETECTION_CONF_OVERRIDES", f'{{"cam1": 0.2, "cam9": {value}}}')
    _assert_startup_error(engine, capsys, "DETECTION_CONF_OVERRIDES[cam9]는 0~1")


class _Boxes:
    """ultralytics Boxes 대신 쓰는 최소 객체(xyxy · conf · cls, 인덱싱)."""

    def __init__(self, xyxy, conf, cls):
        self._xyxy, self._conf, self._cls = xyxy, conf, cls
        self.xyxy = SimpleNamespace(tolist=lambda: list(self._xyxy))
        self.conf = SimpleNamespace(tolist=lambda: list(self._conf))
        self.cls = SimpleNamespace(tolist=lambda: list(self._cls))

    def __len__(self):
        return len(self._xyxy)

    def __getitem__(self, keep):
        return _Boxes([self._xyxy[i] for i in keep], [self._conf[i] for i in keep], [self._cls[i] for i in keep])

    def cpu(self):
        return self

    def numpy(self):
        return self


def test_objects_carry_model_class_and_prefer_fall(engine):
    """v7 클래스 이름을 객체 class로 넘기고, 한 사람 위 person · fall 중복은 fall을 남긴다."""
    adapter = engine.DetectionAdapter("cam1")
    boxes = _Boxes(
        [[100, 300, 300, 400], [105, 305, 295, 400], [500, 100, 550, 300]],
        [0.8, 0.5, 0.9],
        [0.0, 1.0, 0.0],
    )
    adapter.model = Mock(names={0: "person", 1: "fall"})
    adapter.model.predict.return_value = [SimpleNamespace(boxes=boxes)]
    # 남은 두 박스(fall, 서 있는 person)에 추적 ID 7 · 8 (마지막 값 = 남은 박스 순번)
    adapter.tracker.update.return_value = [[0, 0, 0, 0, 7, 0.5, 1, 0], [0, 0, 0, 0, 8, 0.9, 0, 1]]
    frame = adapter.process_frame(np.zeros((720, 1280, 3), dtype=np.uint8), 1, 0, "pts")
    assert [(o["track_id"], o["class"]) for o in frame["objects"]] == [(7, "fall"), (8, "person")]
