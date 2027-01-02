"""
규칙 모듈 진입점: RuleEngine

입출력: docs/interface/rule_module.md 2장. 순수 Python, 시계를 쓰지 않고 입력 ts만 사용한다.
"""
import logging

from .fall import FallRule
from .geometry import roi_ids_for
from .intrusion import IntrusionRule
from .loitering import LoiteringRule

logger = logging.getLogger(__name__)

# 규칙 type → 클래스. 표에 없는 type(leaving은 3.19에서 추가, 이번 모듈에서는 읽기만 함)은 판정하지 않음
RULE_CLASSES = {
    IntrusionRule.TYPE: IntrusionRule,
    LoiteringRule.TYPE: LoiteringRule,
    FallRule.TYPE: FallRule,
}

# 진행 중 이벤트의 update 간격(ms). 엔진 상수: 설정 파일(roi_cam1.json)에는 없음.
# 근거: 판정 정의서 7.2(start / update → 진행 중 5초마다 update, 엔진 상수) · MQTT 규격서 3.2,
# rule_module.md 3장 "update 진행 중 5초마다 1번"과 samples/event_update.json(start ts + 5000).
# 이 간격이면 이벤트 하나당 분당 12건이라 MQTT·DB 부하가 작고, 웹 카드의 진행 시간은 최대 5초 늦게 갱신됨.
UPDATE_INTERVAL_MS = 5000


class RuleEngine:
    """카메라 하나의 ROI 설정으로 프레임마다 roi_ids를 채우고 이벤트를 판정한다."""

    def __init__(self, camera_id, roi_config):
        """roi_config는 MQTT 규격서 3.4 형식(samples/roi_cam1.json)."""
        self.camera_id = camera_id
        self._common, self._rois, self._rules = self._prepare_config(roi_config)
        self._last_ts = None
        self._last_ts_source = None  # close_all 기본 ts_source (마지막으로 판정한 프레임)

    def _prepare_config(self, roi_config):
        """현재 판정 상태를 건드리지 않고 새 설정의 규칙을 ROI 순서대로 만든다."""
        common = roi_config["common"]
        rois = roi_config["rois"]
        rules = []
        for roi in rois:
            if not roi.get("enabled", True):
                continue
            for rule in roi.get("rules", []):
                rule_class = RULE_CLASSES.get(rule["type"])
                if rule_class is None:
                    continue
                rules.append(rule_class(self.camera_id, roi["roi_id"], rule, common, UPDATE_INTERVAL_MS))
        return common, rois, rules

    def process(self, frame):
        """프레임 1개를 처리해 {"objects": roi_ids가 붙은 객체, "events": 이벤트 목록}을 돌려준다."""
        # roi_ids는 track_id가 없거나 conf가 낮은 객체와 enabled false ROI 포함해서 채움
        objects = [
            dict(obj, roi_ids=roi_ids_for(obj["bbox"], self._rois))
            for obj in frame.get("objects", [])
        ]

        ts = frame["ts"]
        if self._last_ts is not None and ts <= self._last_ts:
            # 시간이 되돌아간 프레임은 판정 타이머를 건드리지 않음 (rule_module.md "ts 처리")
            logger.warning(
                "ts가 직전 처리 ts보다 작거나 같아 판정을 건너뜀: ts=%s last_ts=%s camera_id=%s",
                ts, self._last_ts, self.camera_id,
            )
            return {"objects": objects, "events": []}
        self._last_ts = ts
        self._last_ts_source = frame.get("ts_source")

        # 판정 대상: track_id가 있고 conf >= min_conf (rule_module.md D-6, 기본값 = 모델 운영 임계값)
        min_conf = self._common["min_conf"]
        eligible = [
            obj for obj in objects if obj.get("track_id") is not None and obj["conf"] >= min_conf
        ]

        width, height = frame.get("width"), frame.get("height")
        events = []
        for rule in self._rules:
            events.extend(rule.step(ts, frame.get("ts_source"), eligible, width, height))
        return {"objects": objects, "events": events}

    def update_config(self, roi_config, ts):
        """검증된 설정으로 교체하고 이전 규칙의 config_changed 종료 이벤트를 돌려준다.

        새 규칙 생성에 실패하면 이전 규칙과 진행 상태를 그대로 둔다. 교체 후에도
        중복·역순 프레임을 거르기 위해 카메라의 마지막 판정 시각은 유지한다.
        """
        prepared = self._prepare_config(roi_config)
        events = self.close_all(ts, reason="config_changed")
        self._common, self._rois, self._rules = prepared
        return events

    def close_all(self, ts, reason="engine_stop", ts_source=None):
        """진행 중 이벤트를 모두 end해서 이벤트 목록으로 돌려준다(rule_module.md 2장, MQTT 규격서 4.2 ①).

        ts는 호출하는 쪽이 정한다. 엔진 정상 종료는 그 카메라에서 마지막으로 처리한 프레임의 ts(12/12 결정).
        ended_at = ts(규격서 3.2 engine_stop · config_changed). ts_source를 주지 않으면 마지막으로 판정한 프레임의 값.
        이벤트 순서는 process()와 같이 ROI 순서 → track_id 오름차순.
        """
        if ts_source is None:
            ts_source = self._last_ts_source
        events = []
        for rule in self._rules:
            events.extend(rule.close_all(ts, ts_source, reason))
        return events

    def active_count(self):
        """진행 중 이벤트 수(status.active_events). 각 규칙의 state_counts()["active"] 합."""
        return sum(rule.state_counts()["active"] for rule in self._rules)
