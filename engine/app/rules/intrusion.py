"""
침입 판정: 시작 전 후보 처리

기준: docs/interface/rule_module.md 3장 "침입" · "시간대" · "시작 전 트랙 소실"
start 이후의 흐름(update · end · 쿨다운 · 메시지)은 BaseRule(base.py)이 처리한다.
"""
from .base import BaseRule


class IntrusionRule(BaseRule):
    """ROI 하나에 붙은 침입 규칙. 기준점이 ROI 안에 min_ms 이상 있으면 start 조건을 채운다."""

    TYPE = "intrusion"

    def __init__(self, camera_id, roi_id, rule, common, update_interval_ms):
        """rule은 roi_config의 침입 규칙 설정, common은 카메라 공통 설정, update_interval_ms는 엔진 상수."""
        super().__init__(camera_id, roi_id, rule, common, update_interval_ms)
        self.min_ms = rule["min_ms"]

    def _check_candidate(self, ts, obj):
        """후보를 갱신하고, ROI 안에 min_ms 이상 있었으면 entered_at을 돌려준다(아니면 None)."""
        if self.roi_id not in obj["roi_ids"]:
            # start 전에 ROI 밖으로 나가면 후보 폐기
            self._candidates.pop(obj["track_id"], None)
            return None

        cand = self._touch_candidate(obj["track_id"], ts)
        if not self._update_entered_at(cand, ts):
            return None  # 시간대 밖이라 셀 수 없음
        if ts - cand.entered_at >= self.min_ms:
            return cand.entered_at
        return None
