"""파일과 MQTT가 공유하는 ROI 설정 검증 (MQTT 규격서 3.4, 판정 정의서 6장)."""
import logging
import re
from copy import deepcopy
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

logger = logging.getLogger(__name__)

# 쓰러짐의 임시 기준값은 시드와 웹에서 명시한다(12/17 결정).
RULE_DEFAULTS = {
    "intrusion": {"min_ms": 1000, "clear_ms": 2000},
    "loitering": {"dwell_ms": 30000, "clear_ms": 3000},
    "leaving": {"requires": "intrusion", "lookback_ms": 600000},
    "fall": {},
}


def _positive_int(data, key):
    value = data.get(key)
    if type(value) is not int or value <= 0:
        raise ValueError(f"{key}는 양의 정수여야 합니다.")


def _unit_number(value):
    return type(value) in (int, float) and 0 <= value <= 1


def _validate_polygon(polygon):
    if not isinstance(polygon, list) or len(polygon) < 3:
        raise ValueError("polygon에는 꼭짓점이 3개 이상 필요합니다.")
    points = []
    for point in polygon:
        if not isinstance(point, list) or len(point) != 2 or not all(map(_unit_number, point)):
            raise ValueError("polygon 좌표는 0~1 범위의 [x, y]여야 합니다.")
        # R-02와 같이 소수 좌표의 반올림 오차로 일직선이 통과하지 않도록 한다.
        points.append((Decimal(str(point[0])), Decimal(str(point[1]))))
    if sum(x * v - y * u for (x, y), (u, v) in zip(points, points[1:] + points[:1])) == 0:
        raise ValueError("polygon 넓이가 0입니다.")


def _validate_schedule(schedule):
    if schedule is None:
        return
    if not isinstance(schedule, dict):
        raise ValueError("schedule은 객체 또는 null이어야 합니다.")
    tz = schedule.setdefault("tz", "Asia/Seoul")
    if not isinstance(tz, str):
        raise ValueError("schedule.tz는 시간대 이름이어야 합니다.")
    try:
        ZoneInfo(tz)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise ValueError(f"잘못된 schedule.tz: {tz}") from exc
    windows = schedule.get("windows")
    if not isinstance(windows, list) or not windows:
        raise ValueError("schedule.windows에 시간 구간이 필요합니다.")
    for window in windows:
        if not isinstance(window, dict):
            raise ValueError("schedule.windows 항목은 객체여야 합니다.")
        days = window.get("days")
        if not isinstance(days, list) or not days or any(type(d) is not int or not 1 <= d <= 7 for d in days):
            raise ValueError("schedule.days는 1~7의 요일 목록이어야 합니다.")
        for key in ("start", "end"):
            clock = window.get(key)
            if not isinstance(clock, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", clock):
                raise ValueError(f"schedule.{key}는 HH:MM 형식이어야 합니다.")
        if window["start"] == window["end"]:
            raise ValueError("schedule 시작과 종료 시각이 같습니다.")


def _validate_rule(rule):
    if not isinstance(rule, dict):
        raise ValueError("규칙은 객체여야 합니다.")
    kind = rule.get("type")
    if not isinstance(kind, str) or kind not in RULE_DEFAULTS:
        raise ValueError(f"알 수 없는 규칙 type: {kind!r}")
    if "min_conf" in rule:
        raise ValueError("min_conf는 common에만 지정합니다.")
    for key, value in RULE_DEFAULTS[kind].items():
        rule.setdefault(key, value)
    _validate_schedule(rule.setdefault("schedule", None))
    if kind == "leaving":
        if rule["requires"] != "intrusion":
            raise ValueError("leaving.requires는 intrusion이어야 합니다.")
        _positive_int(rule, "lookback_ms")
        return kind
    _positive_int(rule, "clear_ms")
    if kind == "intrusion":
        _positive_int(rule, "min_ms")
    elif kind == "loitering":
        _positive_int(rule, "dwell_ms")
        if not 10000 <= rule["dwell_ms"] <= 600000:
            raise ValueError("dwell_ms는 10000~600000 범위여야 합니다.")
    elif kind == "fall":
        _positive_int(rule, "hold_ms")
        ratio = rule.get("aspect_ratio_min")
        if type(ratio) not in (int, float) or not 0 < ratio < float("inf"):
            raise ValueError("aspect_ratio_min은 유한한 양수여야 합니다.")
    return kind


def _validate_rules(roi, camera_id, source):
    rules = roi.get("rules")
    if not isinstance(rules, list) or not rules:
        raise ValueError("rules에 판정 규칙이 필요합니다.")
    kinds = [_validate_rule(rule) for rule in rules]
    if len(set(kinds)) != len(kinds):
        raise ValueError("같은 ROI에 중복된 규칙이 있습니다.")
    roi_id = roi["roi_id"]
    if (roi_id == "roi-full" and kinds != ["fall"]) or (roi_id != "roi-full" and "fall" in kinds):
        raise ValueError("roi-full은 fall 전용이며 다른 영역에는 fall을 지정할 수 없습니다.")
    if "leaving" not in kinds:
        return
    # 이탈 구현 전에는 일부만 판정하면서 MQTT 버전 전체를 적용했다고 보고하지 않는다.
    if "intrusion" not in kinds and (source == "mqtt" or kinds == ["leaving"]):
        raise ValueError(f"{roi_id}: leaving에는 동일 ROI의 intrusion이 필요합니다.")
    if source == "mqtt":
        raise ValueError(f"{roi_id}: 미지원 규칙 leaving")
    logger.warning("[%s] %s: 파일의 미지원 규칙 leaving을 제외합니다.", camera_id, roi_id)
    roi["rules"] = [rule for rule in rules if rule["type"] != "leaving"]


def validate_roi_config(camera_id, config, *, source):
    """원본을 변경하지 않고 판정용 복사본에 기본값과 파일 호환 정책을 적용한다."""
    if source not in ("file", "mqtt"):
        raise ValueError("설정 출처는 file 또는 mqtt여야 합니다.")
    if not isinstance(config, dict):
        raise ValueError("ROI 설정은 JSON 객체여야 합니다.")
    if config.get("schema_version") != "1.0":
        raise ValueError("schema_version은 1.0이어야 합니다.")
    if config.get("camera_id") != camera_id:
        raise ValueError(f"camera_id가 다릅니다: {config.get('camera_id')!r}")
    _positive_int(config, "config_version")
    _positive_int(config, "updated_at")
    common = config.get("common")
    if not isinstance(common, dict) or not _unit_number(common.get("min_conf")):
        raise ValueError("common.min_conf는 0~1 범위의 숫자여야 합니다.")
    _positive_int(common, "track_lost_ms")
    _positive_int(common, "cooldown_ms")
    # MQTT에서는 빈 목록도 유효하며 roi-full이 필수는 아니다.
    if not isinstance(config.get("rois"), list):
        raise ValueError("rois는 배열이어야 합니다.")
    result = deepcopy(config)
    ids = set()
    for roi in result["rois"]:
        if not isinstance(roi, dict):
            raise ValueError("ROI는 객체여야 합니다.")
        roi_id = roi.get("roi_id")
        if not isinstance(roi_id, str) or not re.fullmatch("[a-z0-9-]+", roi_id) or roi_id in ids:
            raise ValueError(f"잘못되거나 중복된 roi_id: {roi_id!r}")
        ids.add(roi_id)
        if not isinstance(roi.get("name"), str) or not roi["name"].strip():
            raise ValueError(f"{roi_id}: name이 필요합니다.")
        if not isinstance(roi.get("enabled"), bool):
            raise ValueError(f"{roi_id}: enabled는 불리언이어야 합니다.")
        _validate_polygon(roi.get("polygon"))
        _validate_rules(roi, camera_id, source)
    return result
