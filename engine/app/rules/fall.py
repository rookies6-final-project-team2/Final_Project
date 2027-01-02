"""
쓰러짐 판정: 시작 전 후보 처리와 진행 중 조건

기준: docs/interface/rule_module.md 3장 "쓰러짐 (3.30)" · "시각 필드", samples/event_fall_start.json
start 이후의 흐름(update · end · 쿨다운 · 메시지 · 트랙 소실 · 시간대)은 BaseRule(base.py)이 처리한다.

조건 = 기준점이 ROI(roi-full) 안 그리고 탐지 모델이 낸 클래스가 fall(v7, 1/2 변경. 이전 bbox 가로/세로 비율 규칙은
정면·위에서 본 쓰러짐을 못 잡아 제거: model/experiments/fall_2class_v7_960/summary.md 9절).
- start 전: 조건이 hold_ms 이상 이어지면 start. 조건이 깨지면(person으로 바뀌거나 ROI 밖) 후보를 바로 버림.
  안 보이거나 conf < min_conf인 프레임은 조건 깨짐이 아니라 BaseRule의 시작 전 트랙 소실 규칙을 따름.
- start 후: 조건이 깨진 상태가 clear_ms 이상이면 condition_cleared(ended_at = 조건이 처음 깨진 프레임).
"""
from .base import BaseRule

FALL_CLASS = "fall"


class FallRule(BaseRule):
    """ROI 하나에 붙은 쓰러짐 규칙. fall 클래스로 검출된 사람이 hold_ms 이상 이어지면 start 조건을 채운다."""

    TYPE = "fall"

    def __init__(self, camera_id, roi_id, rule, common, update_interval_ms):
        """rule은 roi_config의 쓰러짐 규칙 설정(hold_ms · clear_ms · schedule)."""
        super().__init__(camera_id, roi_id, rule, common, update_interval_ms)
        self.hold_ms = rule["hold_ms"]

    def _condition_holds(self, obj):
        """기준점이 ROI 안이고 객체 클래스가 fall이면 True."""
        return self.roi_id in obj["roi_ids"] and obj.get("class") == FALL_CLASS

    def _check_candidate(self, ts, obj):
        """후보를 갱신하고, 조건이 hold_ms 이상 이어졌으면 entered_at을 돌려준다(아니면 None).

        entered_at = 조건을 처음 만족한 프레임(Candidate.first_in_roi, schedule이 있으면 구간 시작과 max).
        """
        if not self._condition_holds(obj):
            # start 전에 조건이 깨지면 후보 폐기. 다시 만족한 프레임부터 새로 셈
            self._candidates.pop(obj["track_id"], None)
            return None

        cand = self._touch_candidate(obj["track_id"], ts)
        if not self._update_entered_at(cand, ts):
            return None  # 시간대 밖이라 셀 수 없음
        if ts - cand.entered_at >= self.hold_ms:
            return cand.entered_at
        return None
