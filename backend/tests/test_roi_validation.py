"""R-02 요청 검증과 R-01 응답 필터의 차이를 DB 없이 확인한다."""

from copy import deepcopy

import pytest
from pydantic import TypeAdapter, ValidationError

from app.api.roi_schemas import RoiConfigResponse, RoiRuleRequest, RoiSaveRequest
from app.roi_defaults import default_roi_config

rule_adapter = TypeAdapter(RoiRuleRequest)


def door_roi():
    return {
        "roi_id": "roi-door", "name": "출입구", "enabled": True,
        "polygon": [[0, 0], [1, 0], [0, 1]],
        "rules": [{"type": "intrusion", "min_ms": 500, "clear_ms": 2000}],
    }


@pytest.fixture
def payload():
    return {
        "config_version": None,
        "common": {"track_lost_ms": 1500, "cooldown_ms": 10000},
        "rois": default_roi_config()["rois"],
    }


def test_web_save_round_trip(payload):
    assert RoiSaveRequest.model_validate(payload).model_dump(mode="json") == payload
    payload["config_version"] = 2
    full = payload["rois"][0]
    full.update(name="축소 영역", enabled=False, polygon=[[0, 0], [1, 0], [0.5, 0.5]])
    full["rules"][0]["schedule"] = {
        "tz": "Asia/Seoul",
        "windows": [
            {"days": [1], "start": "22:00", "end": "07:00"},
            {"days": [6, 7], "start": "09:00", "end": "12:00"},
        ],
    }
    payload["rois"].append({
        **full, "roi_id": "roi-door", "name": "출입구", "enabled": True,
        "rules": [
            {"type": "intrusion", "min_ms": 500, "clear_ms": 2000, "extra": [1, 2]},
            {"type": "leaving", "requires": "intrusion", "lookback_ms": 600000},
            {"type": "loitering", "dwell_ms": 30000, "clear_ms": 3000, "options": {"threshold": 0.7}},
        ],
    })
    original = deepcopy(payload)
    assert RoiSaveRequest.model_validate(payload).model_dump(mode="json", exclude_unset=True) == original
    assert payload == original


def test_response_only_filters_min_conf(payload):
    payload["common"]["min_conf"] = 0.1
    rule = payload["rois"][0]["rules"][0]
    rule.update(min_conf=0.2, extra=True)
    response = RoiConfigResponse(camera_id="cam1", updated_at=None, applied=None, **payload)
    result = response.model_dump()
    assert "min_conf" not in result["common"]
    assert result["rois"][0]["rules"][0] == {k: v for k, v in rule.items() if k != "min_conf"}
    assert rule["min_conf"] == 0.2


@pytest.mark.parametrize("field", ["config_version", "common", "rois"])
def test_required_fields(payload, field):
    del payload[field]
    with pytest.raises(ValidationError):
        RoiSaveRequest.model_validate(payload)


@pytest.mark.parametrize("changes", [
    {"config_version": 0}, {"config_version": True}, {"config_version": "1"},
    {"common": None}, {"common": {"track_lost_ms": 1}}, {"common": {"cooldown_ms": 1}},
    {"rois": []},
])
def test_invalid_config(payload, changes):
    with pytest.raises(ValidationError):
        RoiSaveRequest.model_validate({**payload, **changes})


@pytest.mark.parametrize("key", ["track_lost_ms", "cooldown_ms"])
@pytest.mark.parametrize("value", [None, True, "100", 0, -1, 1.5])
def test_common_requires_positive_integers(payload, key, value):
    payload["common"][key] = value
    with pytest.raises(ValidationError):
        RoiSaveRequest.model_validate(payload)


@pytest.mark.parametrize("target", ["common", "fall", "intrusion"])
@pytest.mark.parametrize("value", [None, 0.5])
def test_reject_min_conf(payload, target, value):
    payload["rois"].append(door_roi())
    sections = {roi["rules"][0]["type"]: roi["rules"][0] for roi in payload["rois"]}
    section = payload["common"] if target == "common" else sections[target]
    section["min_conf"] = value
    with pytest.raises(ValidationError, match="min_conf"):
        RoiSaveRequest.model_validate(payload)


@pytest.mark.parametrize("changes", [
    {"name": "  "}, {"enabled": 1}, {"rules": []},
    {"rules": [{"type": "intrusion", "min_ms": 500, "clear_ms": 2000}]},
    {"polygon": [[0, 0], [1, 1]]},
    *[{"polygon": [[0, 0], [1, 1], point]} for point in
      [[0], [0, 1, 2], [-0.1, 0], [0, 1.1], [True, 0], ["0", 1], [float("nan"), 1]]],
])
def test_invalid_roi(payload, changes):
    payload["rois"][0].update(changes)
    with pytest.raises(ValidationError):
        RoiSaveRequest.model_validate(payload)


@pytest.mark.parametrize("roi_id,name", [
    ("roi-full", "다른 이름"), ("roi-door", " 화면 전체 "), ("Bad_ID", "출입구"),
])
def test_roi_identity(payload, roi_id, name):
    roi = payload["rois"][0] if roi_id == "roi-full" else door_roi()
    payload["rois"].append({**roi, "roi_id": roi_id, "name": name})
    with pytest.raises(ValidationError):
        RoiSaveRequest.model_validate(payload)


def test_missing_full_roi(payload):
    payload["rois"] = [door_roi()]
    with pytest.raises(ValidationError, match="roi-full"):
        RoiSaveRequest.model_validate(payload)


@pytest.fixture(params=[
    {"type": "intrusion", "min_ms": 500, "clear_ms": 2000},
    {"type": "loitering", "dwell_ms": 10000, "clear_ms": 3000},
    {"type": "leaving", "requires": "intrusion", "lookback_ms": 600000},
], ids=["intrusion", "loitering", "leaving"])
def regular_rule(request):
    return request.param


def test_full_roi_rejects_extra_rule(payload, regular_rule):
    payload["rois"][0]["rules"].append(regular_rule)
    with pytest.raises(ValidationError, match="roi-full"):
        RoiSaveRequest.model_validate(payload)


@pytest.mark.parametrize("enabled", [True, False])
def test_fall_outside_full_roi(payload, enabled):
    full = payload["rois"][0]
    full["enabled"] = False
    payload["rois"].append({**door_roi(), "enabled": enabled, "rules": full["rules"]})
    with pytest.raises(ValidationError, match="roi-full에만"):
        RoiSaveRequest.model_validate(payload)


def test_rule_uniqueness_is_per_roi(payload, regular_rule):
    door = {**door_roi(), "rules": [regular_rule]}
    yard = {**deepcopy(door), "roi_id": "roi-yard", "name": "마당"}
    payload["rois"].extend([door, yard])
    RoiSaveRequest.model_validate(payload)
    door["rules"].append({**regular_rule, "schedule": None})
    with pytest.raises(ValidationError, match="중복"):
        RoiSaveRequest.model_validate(payload)


@pytest.mark.parametrize("rule", [
    {}, {"type": " "}, {"type": "intrusion", "min_ms": 500},
    {"type": "intrusion", "min_ms": False, "clear_ms": 100},
    {"type": "leaving", "requires": "fall", "lookback_ms": 100},
    {"type": "leaving", "requires": "intrusion"},
    {"type": "fall", "hold_ms": 0, "clear_ms": 100},
    *[{"type": "loitering", "dwell_ms": ms, "clear_ms": 100} for ms in (9999, 600001)],
])
def test_invalid_rule(rule):
    with pytest.raises(ValidationError):
        rule_adapter.validate_python(rule)


@pytest.mark.parametrize("key", ["hold_ms", "clear_ms"])
def test_required_fall_params(payload, key):
    del payload["rois"][0]["rules"][0][key]
    with pytest.raises(ValidationError, match=key):
        RoiSaveRequest.model_validate(payload)


def test_legacy_aspect_ratio_min_is_kept_as_extra():
    """1/2 이전에 저장된 aspect_ratio_min은 거부하지 않는다(엔진이 판정에 쓰지 않음)."""
    rule = {"type": "fall", "aspect_ratio_min": 1.2, "hold_ms": 2000, "clear_ms": 3000}
    assert rule_adapter.validate_python(rule).model_dump(exclude_unset=True) == rule


@pytest.mark.parametrize("ms", [10000, 600000])
def test_dwell_bounds(ms):
    rule = {"type": "loitering", "dwell_ms": ms, "clear_ms": 100}
    assert rule_adapter.validate_python(rule).model_dump(exclude_unset=True) == rule


@pytest.mark.parametrize("window", [
    {"days": []}, {"days": [0]}, {"days": [8]}, {"days": [True]},
    {"start": "24:00"}, {"start": "9:00"}, {"end": "12:60"}, {"end": "22:00"},
])
def test_invalid_schedule(payload, window):
    payload["rois"][0]["rules"][0]["schedule"] = {
        "tz": "Asia/Seoul",
        "windows": [{"days": [1], "start": "22:00", "end": "07:00", **window}],
    }
    with pytest.raises(ValidationError):
        RoiSaveRequest.model_validate(payload)


@pytest.mark.parametrize("schedule", [
    None,
    {"tz": "Asia/Seoul", "windows": [{"days": [1], "start": "22:00", "end": "07:00"}], "extra": 1},
])
def test_rule_preserves_schedule_and_extra_fields(schedule):
    rule = {
        "type": "leaving", "requires": "intrusion", "lookback_ms": 600000,
        "schedule": schedule, "options": {"limit": 3},
    }
    assert rule_adapter.validate_python(rule).model_dump(exclude_unset=True) == rule


@pytest.mark.parametrize("polygon", [
    [[0, 0], [0, 0], [0, 0]],
    [[0, 0], [1, 1], [1, 1]],
    [[0.1, 0.2], [0.2, 0.3], [0.3, 0.4]],
])
def test_zero_area(payload, polygon):
    payload["rois"][0]["polygon"] = polygon
    with pytest.raises(ValidationError, match="넓이"):
        RoiSaveRequest.model_validate(payload)


@pytest.mark.parametrize("polygon", [
    [[0, 0], [0, 1], [1, 0]],
    [[0, 0], [1, 0], [0.4, 0.4], [0, 1]],
    [[0, 0], [0.0000001, 0], [0, 0.0000001]],
])
def test_nonzero_area_preserves_vertices(payload, polygon):
    payload["rois"][0]["polygon"] = polygon
    assert RoiSaveRequest.model_validate(payload).model_dump(mode="json") == payload
