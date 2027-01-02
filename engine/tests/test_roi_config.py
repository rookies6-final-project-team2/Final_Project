"""파일·MQTT ROI 설정 검증. 브로커나 모델 없이 실제 시연 설정을 사용한다."""
import json
from copy import deepcopy
from pathlib import Path

import pytest

from app.roi_config import validate_roi_config
from app.rules import RuleEngine

SAMPLES = Path(__file__).resolve().parents[2] / "docs" / "interface" / "samples"


@pytest.fixture
def config():
    return json.loads((SAMPLES / "roi_cam1_trespass03.json").read_text(encoding="utf-8"))


def mqtt(config):
    return validate_roi_config("cam1", config, source="mqtt")


@pytest.mark.parametrize("key", ["schema_version", "camera_id", "config_version", "updated_at", "common", "rois"])
def test_missing_required_field(config, key):
    del config[key]
    with pytest.raises(ValueError, match=key):
        mqtt(config)


@pytest.mark.parametrize("value", [None, [], "{}", True])
def test_requires_json_object(value):
    with pytest.raises(ValueError, match="JSON"):
        mqtt(value)


@pytest.mark.parametrize("key,value", [
    ("schema_version", 1.0), ("camera_id", "cam2"), ("config_version", True),
    ("config_version", 0), ("updated_at", -1), ("updated_at", 1.5), ("rois", {}),
])
def test_invalid_header(config, key, value):
    config[key] = value
    with pytest.raises(ValueError, match=key):
        mqtt(config)


@pytest.mark.parametrize("key,value", [
    ("track_lost_ms", False), ("track_lost_ms", 0), ("cooldown_ms", -1), ("cooldown_ms", 1.5),
    ("min_conf", True), ("min_conf", "0.1"), ("min_conf", -0.1), ("min_conf", 1.1),
    ("min_conf", float("nan")), ("min_conf", float("inf")),
])
def test_invalid_common(config, key, value):
    config["common"][key] = value
    with pytest.raises(ValueError, match=key):
        mqtt(config)


@pytest.mark.parametrize("limit", [0, 1])
def test_empty_rois_is_valid_config(config, limit):
    config["common"]["min_conf"] = limit
    config["rois"] = []
    assert mqtt(config) == config


@pytest.mark.parametrize("key,value", [
    ("roi_id", "ROI A"), ("roi_id", "roi-door"), ("name", " "), ("enabled", 1),
    ("rules", []), ("rules", [{"type": "loitering"}] * 2),
    ("polygon", [[0, 0], [1, 0]]), ("polygon", [[0, 0], [1, 0], [0]]),
    ("polygon", [[0, 0], [1, 0], [False, 1]]), ("polygon", [[0, 0], [1, 0], [1.01, 1]]),
    ("polygon", [[0, 0], [1, 0], [0, float("nan")]]),
    ("polygon", [[0.1, 0.2], [0.2, 0.3], [0.3, 0.4]]),
])
def test_invalid_roi(config, key, value):
    config["rois"][0][key] = value
    with pytest.raises(ValueError):
        mqtt(config)


@pytest.mark.parametrize("index,key,value", [
    (0, "dwell_ms", 9999), (0, "dwell_ms", 600001), (0, "clear_ms", 0),
    (1, "min_ms", True), (1, "min_conf", 0.3), (2, "hold_ms", -1),
])
def test_invalid_rule(config, index, key, value):
    config["rois"][index]["rules"][0][key] = value
    with pytest.raises(ValueError, match=key):
        mqtt(config)


@pytest.mark.parametrize("key", ["hold_ms", "clear_ms"])
def test_fall_requires_explicit_thresholds(config, key):
    del config["rois"][2]["rules"][0][key]
    with pytest.raises(ValueError, match=key):
        mqtt(config)


def test_fall_legacy_aspect_ratio_min_is_ignored(config):
    """1/2 이전 설정(DB·파일)에 남은 aspect_ratio_min은 거부하지 않고 판정에 쓰지 않는다."""
    config["rois"][2]["rules"][0]["aspect_ratio_min"] = 1.2
    assert mqtt(config)["rois"][2]["rules"][0]["aspect_ratio_min"] == 1.2


def test_defaults_and_overnight_schedule_do_not_mutate_input(config):
    config["rois"] = config["rois"][:1]
    window = {"days": [1, 7], "start": "22:00", "end": "07:00"}
    config["rois"][0]["rules"] = [
        {"type": "loitering", "extra": "keep"},
        {"type": "intrusion", "schedule": {"windows": [window]}},
    ]
    original = deepcopy(config)
    validated = mqtt(config)
    assert validated["rois"][0]["rules"] == [
        {"type": "loitering", "dwell_ms": 30000, "clear_ms": 3000, "schedule": None, "extra": "keep"},
        {"type": "intrusion", "min_ms": 1000, "clear_ms": 2000,
         "schedule": {"tz": "Asia/Seoul", "windows": [window]}},
    ]
    RuleEngine("cam1", validated)
    assert config == original


@pytest.mark.parametrize("key,value", [
    ("days", []), ("days", [True]), ("days", [0]), ("days", [8]),
    ("start", "9:00"), ("start", "24:00"), ("end", "01:60"), ("end", "22:00"),
])
def test_invalid_schedule_window(config, key, value):
    window = {"days": [1], "start": "22:00", "end": "07:00"}
    window[key] = value
    config["rois"][0]["rules"][0]["schedule"] = {"windows": [window]}
    with pytest.raises(ValueError, match="schedule"):
        mqtt(config)


@pytest.mark.parametrize("schedule", [{"tz": "Invalid/Zone", "windows": []}, {"windows": []}, []])
def test_invalid_schedule(config, schedule):
    config["rois"][0]["rules"][0]["schedule"] = schedule
    with pytest.raises(ValueError, match="schedule"):
        mqtt(config)


@pytest.mark.parametrize("source", ["file", "mqtt"])
def test_unknown_rule_is_rejected_even_when_disabled(config, source):
    config["rois"][0]["enabled"] = False
    config["rois"][0]["rules"].append({"type": "unknown"})
    with pytest.raises(ValueError, match="unknown"):
        validate_roi_config("cam1", config, source=source)


@pytest.mark.parametrize("types,reason", [
    (["leaving"], "동일 ROI"),
    (["loitering", "leaving"], "동일 ROI"),  # 다른 ROI의 intrusion은 선행 조건을 충족하지 않는다.
    (["intrusion", "leaving"], "미지원"),
    (["intrusion", "loitering", "leaving"], "미지원"),
])
def test_mqtt_rejects_whole_config_with_leaving(config, types, reason):
    config["rois"][0]["rules"] = [{"type": kind} for kind in types]
    original = deepcopy(config)
    with pytest.raises(ValueError, match=reason):
        mqtt(config)
    assert config == original


def test_file_cannot_drop_its_only_rule(config):
    config["rois"][0]["rules"] = [{"type": "leaving"}]
    with pytest.raises(ValueError, match="동일 ROI"):
        validate_roi_config("cam1", config, source="file")


@pytest.mark.parametrize("key,value", [("requires", "loitering"), ("lookback_ms", False)])
def test_file_compatibility_does_not_hide_malformed_leaving(config, key, value):
    config["rois"][0]["rules"].append({"type": "leaving", key: value})
    with pytest.raises(ValueError, match=key):
        validate_roi_config("cam1", config, source="file")
