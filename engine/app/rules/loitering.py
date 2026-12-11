"""
배회 판정: 시작 전 후보 처리

기준: docs/interface/rule_module.md 3장 "배회 (D-3 확정)" · "시간대" · "시작 전 트랙 소실"
start 이후의 흐름(update · end · 쿨다운 · 메시지)은 BaseRule(base.py)이 처리한다.

침입과 다른 점: start 전에 ROI 밖으로 나가도 바로 후보를 버리지 않는다.
clear_ms 안에 돌아오면 entered_at을 그대로 두어 체류 시간을 이어서 센다(밖에 있던 시간 포함).
"""
from .base import BaseRule


class LoiteringRule(BaseRule):
    """ROI 하나에 붙은 배회 규칙. 기준점이 ROI에 dwell_ms 이상 머물면 start 조건을 채운다."""

    TYPE = "loitering"

    def __init__(self, camera_id, roi_id, rule, common, update_interval_ms):
        """rule은 roi_config의 배회 규칙 설정(dwell_ms · clear_ms · schedule)."""
        super().__init__(camera_id, roi_id, rule, common, update_interval_ms)
        # dwell_ms 허용 범위(10초~10분, 판정 정의서 D-3)는 설정을 만드는 쪽에서 검사한다고 보고 여기서는 그대로 씀
        self.dwell_ms = rule["dwell_ms"]

    def _check_candidate(self, ts, obj):
        """후보를 갱신하고, 체류 시간이 dwell_ms 이상이면 entered_at을 돌려준다(아니면 None)."""
        track_id = obj["track_id"]

        if self.roi_id in obj["roi_ids"]:
            cand = self._touch_candidate(track_id, ts)
            cand.outside_since = None  # clear_ms 안에 돌아옴 → 이어서 셈
            if not self._update_entered_at(cand, ts):
                return None  # 시간대 밖이라 셀 수 없음
            if ts - cand.entered_at >= self.dwell_ms:
                return cand.entered_at
            return None

        cand = self._candidates.get(track_id)
        if cand is None:
            return None  # ROI 밖에서 처음 보면 후보를 만들지 않음
        cand.last_seen = ts  # 밖이어도 본 것으로 셈 (track_lost_ms로 버려지지 않게)
        if cand.outside_since is None:
            cand.outside_since = ts  # 처음 나간 프레임
        if ts - cand.outside_since >= self.clear_ms:
            # 밖에 clear_ms 이상 있었으면 start 전이므로 체류 시간 초기화(후보 폐기)
            del self._candidates[track_id]
        return None

    def _expire_unseen(self, ts, cand):
        """밖으로 나간 뒤 안 보이는 후보도 나간 지 clear_ms가 지나면 버린다."""
        # 마지막으로 본 위치가 ROI 안이면(outside_since 없음) track_lost_ms 규칙만 적용
        return cand.outside_since is not None and ts - cand.outside_since >= self.clear_ms
