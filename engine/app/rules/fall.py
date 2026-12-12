"""
쓰러짐 판정: 시작 전 후보 처리와 진행 중 조건

기준: docs/interface/rule_module.md 3장 "쓰러짐 (3.30)" · "시각 필드", samples/event_fall_start.json
start 이후의 흐름(update · end · 쿨다운 · 메시지 · 트랙 소실 · 시간대)은 BaseRule(base.py)이 처리한다.

조건 = 기준점이 ROI(roi-full) 안 그리고 bbox 가로/세로 비율(픽셀 기준) >= aspect_ratio_min.
- start 전: 조건이 hold_ms 이상 이어지면 start. 조건이 깨지면(비율 미만 또는 ROI 밖) 후보를 바로 버림.
  안 보이거나 conf < min_conf인 프레임은 조건 깨짐이 아니라 BaseRule의 시작 전 트랙 소실 규칙을 따름.
- start 후: 조건이 깨진 상태가 clear_ms 이상이면 condition_cleared(ended_at = 조건이 처음 깨진 프레임).
화면 가장자리에서 잘린 bbox는 규칙으로 막지 않음(영상 확인 결과에 기록, 12/12).
"""
from .base import BaseRule


def pixel_aspect_ratio(bbox, width, height):
    """정규화 bbox [x1, y1, x2, y2]의 픽셀 기준 가로/세로 비율. 계산할 수 없으면 None.

    width·height가 없거나 0 이하이거나, bbox 높이가 0 이하이면 None.
    """
    if not width or not height or width <= 0 or height <= 0:
        return None
    x1, y1, x2, y2 = bbox
    height_px = (y2 - y1) * height
    if height_px <= 0:
        return None
    return (x2 - x1) * width / height_px


class FallRule(BaseRule):
    """ROI 하나에 붙은 쓰러짐 규칙. 누운 자세(가로로 긴 bbox)가 hold_ms 이상 이어지면 start 조건을 채운다."""

    TYPE = "fall"

    def __init__(self, camera_id, roi_id, rule, common, update_interval_ms):
        """rule은 roi_config의 쓰러짐 규칙 설정(aspect_ratio_min · hold_ms · clear_ms · schedule)."""
        super().__init__(camera_id, roi_id, rule, common, update_interval_ms)
        self.aspect_ratio_min = rule["aspect_ratio_min"]
        self.hold_ms = rule["hold_ms"]

    def _condition_holds(self, obj):
        """기준점이 ROI 안이고 픽셀 비율이 aspect_ratio_min 이상이면 True.

        width·height가 없으면 비율을 계산할 수 없으므로 조건 불만족(경고 로그는 engine.py가 카메라 단위로 남김).
        """
        if self.roi_id not in obj["roi_ids"]:
            return False
        ratio = pixel_aspect_ratio(obj["bbox"], self.frame_width, self.frame_height)
        return ratio is not None and ratio >= self.aspect_ratio_min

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
