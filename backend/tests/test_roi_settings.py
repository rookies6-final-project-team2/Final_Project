"""DB와 브로커 없이 ROI 판정 최소 신뢰도 설정을 검증한다."""

import pytest

from app.config import RoiSettings


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """실행 환경에 설정된 ROI 임계값이 테스트에 섞이지 않게 한다."""
    monkeypatch.delenv("ROI_MIN_CONF", raising=False)
    monkeypatch.delenv("ROI_MIN_CONF_OVERRIDES", raising=False)


def test_default_ignores_detection_conf(monkeypatch):
    """ROI 설정이 없으면 엔진 탐지 설정과 무관하게 수집 기본값을 쓴다."""
    monkeypatch.setenv("DETECTION_CONF", "0.8")
    monkeypatch.setenv("DETECTION_CONF_OVERRIDES", '{"cam1": 0.9}')
    settings = RoiSettings.from_env()
    assert settings.min_conf_for("cam1") == 0.10
    assert settings.min_conf_for("cam2") == 0.10


@pytest.mark.parametrize("common, overrides, expected", [
    ("", "", 0.10),
    ("  ", "  ", 0.10),
    ("0.10", "{}", 0.10),
    ("0.25", "", 0.25),
    ("0", "{}", 0.0),
    ("1", "{}", 1.0),
])
def test_common_conf(monkeypatch, common, overrides, expected):
    """빈 설정, 수집 설정과 공통값의 양쪽 경계를 확인한다."""
    monkeypatch.setenv("ROI_MIN_CONF", common)
    monkeypatch.setenv("ROI_MIN_CONF_OVERRIDES", overrides)
    assert RoiSettings.from_env().min_conf_for("cam1") == expected


def test_camera_overrides(monkeypatch):
    """카메라별 값은 공통값보다 우선하며 다른 카메라에 영향을 주지 않는다."""
    monkeypatch.setenv("ROI_MIN_CONF", "0.25")
    monkeypatch.setenv("ROI_MIN_CONF_OVERRIDES", '{"cam1": 0, "cam2": 1, "gate-3": 0.35}')
    settings = RoiSettings.from_env()
    assert settings.min_conf_for("cam1") == 0
    assert settings.min_conf_for("cam2") == 1
    assert settings.min_conf_for("gate-3") == 0.35
    assert settings.min_conf_for("cam4") == 0.25


@pytest.mark.parametrize("value", ["bad", "true", "-0.1", "1.1", "NaN", "inf", "-inf"])
def test_invalid_common_conf(monkeypatch, value):
    """카메라별 설정이 있어도 잘못된 공통값을 거부한다."""
    monkeypatch.setenv("ROI_MIN_CONF", value)
    monkeypatch.setenv("ROI_MIN_CONF_OVERRIDES", '{"cam1": 0.2}')
    with pytest.raises(RuntimeError, match="ROI_MIN_CONF는"):
        RoiSettings.from_env()


@pytest.mark.parametrize("value", ["{", "[]", "null", "true", "0.1", '"cam1"'])
def test_invalid_overrides(monkeypatch, value):
    """카메라별 설정은 올바른 JSON 객체만 허용한다."""
    monkeypatch.setenv("ROI_MIN_CONF_OVERRIDES", value)
    with pytest.raises(RuntimeError, match="ROI_MIN_CONF_OVERRIDES.*JSON"):
        RoiSettings.from_env()


@pytest.mark.parametrize("camera_id", ["", "Cam1", "cam_1", "cam/1", "cam 1"])
def test_invalid_camera_id(monkeypatch, camera_id):
    """MQTT 카메라 ID 형식을 벗어난 키를 거부한다."""
    monkeypatch.setenv("ROI_MIN_CONF_OVERRIDES", f'{{"{camera_id}": 0.2}}')
    with pytest.raises(RuntimeError, match="ROI_MIN_CONF_OVERRIDES 카메라 ID"):
        RoiSettings.from_env()


@pytest.mark.parametrize("value", [
    '"0.3"', "true", "false", "null", "[]", "{}", "-0.1", "1.1", "NaN", "Infinity", "-Infinity", "1e999",
])
def test_invalid_camera_conf(monkeypatch, value):
    """설정 로드 시 모든 카메라의 값이 0~1 범위의 유한한 숫자인지 확인한다."""
    monkeypatch.setenv("ROI_MIN_CONF_OVERRIDES", f'{{"cam1": 0.2, "cam9": {value}}}')
    with pytest.raises(RuntimeError, match=r"ROI_MIN_CONF_OVERRIDES\[cam9\]"):
        RoiSettings.from_env()
