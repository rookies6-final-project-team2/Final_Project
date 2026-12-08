"""
침입 판정 (start까지)

기준: docs/interface/rule_module.md 2.2장(이벤트 필드), 3장(판정 규칙)
상태: 후보(PENDING) → 진행(ACTIVE). update · end · 쿨다운은 아직 구현하지 않음.
시계를 쓰지 않고 입력 ts(epoch ms)만 사용한다.
"""
import copy
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

_DAY_MS = 24 * 3600 * 1000


def _parse_hhmm(text):
    """'HH:MM' 문자열을 자정 기준 ms로 바꾼다."""
    hour, minute = text.split(":")
    return (int(hour) * 60 + int(minute)) * 60 * 1000


class Schedule:
    """판정 시간대(schedule). None이면 항상 판정한다."""

    def __init__(self, schedule):
        """schedule 설정({"tz", "windows"} 또는 None)을 해석한다."""
        self._tz = None
        self._windows = []
        if schedule is None:
            return
        # tz를 만들 때 잘못된 이름이면 첫 프레임이 아니라 시작할 때 실패하게 함
        self._tz = ZoneInfo(schedule["tz"])
        for window in schedule["windows"]:
            self._windows.append(
                (set(window["days"]), _parse_hhmm(window["start"]), _parse_hhmm(window["end"]))
            )

    @property
    def always(self):
        """schedule이 null이라 항상 판정하면 True."""
        return self._tz is None

    def contains(self, ts):
        """ts(epoch ms)가 시간대 안이면 True. 시작은 포함, 끝은 제외."""
        if self.always:
            return True
        return self.window_start(ts) is not None

    def window_start(self, ts):
        """ts가 속한 시간대 구간의 시작 시각(epoch ms). 시간대 밖이거나 schedule이 null이면 None."""
        if self.always:
            return None
        # 초 단위까지만 datetime에 맡기고 ms는 정수로 따로 더해 float 오차를 피함
        dt = datetime.fromtimestamp(ts // 1000, self._tz)
        tod = ((dt.hour * 60 + dt.minute) * 60 + dt.second) * 1000 + ts % 1000
        today = dt.isoweekday()  # 1=월요일 … 7=일요일
        yesterday = 7 if today == 1 else today - 1
        for days, start, end in self._windows:
            if start < end:
                if today in days and start <= tod < end:
                    return self._clock_ts(dt, start)
            elif end < start:
                # 자정을 넘는 구간(22:00~07:00). 구간이 속한 요일은 시작한 날 기준으로 봄
                # (월요일 22:00 시작 구간의 화요일 02:00 은 days에 월요일이 있어야 함). 윤수연 확인 12/8
                if today in days and tod >= start:
                    return self._clock_ts(dt, start)
                if yesterday in days and tod < end:
                    return self._clock_ts(dt - timedelta(days=1), start)
            # start == end 는 빈 구간으로 취급 (규칙 문서에 정의 없음)
        return None

    @staticmethod
    def _clock_ts(dt, clock_ms):
        """dt와 같은 날짜의 clock_ms(자정 기준 ms) 시각을 epoch ms로 돌려준다."""
        hour, rest = divmod(clock_ms, 3600 * 1000)
        minute = rest // (60 * 1000)
        return int(dt.replace(hour=hour, minute=minute, second=0, microsecond=0).timestamp()) * 1000


@dataclass
class _Candidate:
    """시작 전(PENDING) 상태.

    first_in_roi: 기준점이 ROI에 들어온 실제 첫 프레임 ts (시간대 밖이어도 기록)
    last_seen: 마지막으로 본 프레임 ts
    window_start: 지금 세고 있는 시간대 구간의 시작 시각 (시간대 밖이거나 아직 안 셌으면 None)
    entered_at: 이벤트에 기록할 진입 시각 = max(first_in_roi, window_start) (세기 전에는 None)
    """

    first_in_roi: int
    last_seen: int
    window_start: int = None
    entered_at: int = None


@dataclass
class _Active:
    """진행 중(ACTIVE) 상태. update · end가 붙으면 seq · last_update 등을 여기에 추가한다."""

    event_id: str
    entered_at: int
    started_at: int
    seq: int


class IntrusionRule:
    """ROI 하나에 붙은 침입 규칙 하나의 상태를 관리하고 start 이벤트를 만든다."""

    TYPE = "intrusion"

    def __init__(self, camera_id, roi_id, rule, common):
        """rule은 roi_config의 침입 규칙 설정, common은 카메라 공통 설정(min_conf 등)."""
        self.camera_id = camera_id
        self.roi_id = roi_id
        self.min_ms = rule["min_ms"]
        self.track_lost_ms = common["track_lost_ms"]
        self.schedule = Schedule(rule.get("schedule"))
        # 이벤트의 rule 필드: 판정에 실제로 쓴 값 전부 (판정별 키 + schedule + common 3개)
        self._rule_fields = copy.deepcopy(rule)
        for key in ("min_conf", "track_lost_ms", "cooldown_ms"):
            self._rule_fields[key] = common[key]
        self._candidates = {}  # track_id -> _Candidate
        self._active = {}  # track_id -> _Active (end 구현 전까지는 계속 남음)

    def step(self, ts, ts_source, eligible):
        """판정 대상 객체(track_id 있고 min_conf 이상)로 상태를 갱신하고 이번 프레임의 이벤트를 돌려준다."""
        # 안 보인 지 track_lost_ms를 넘긴 후보는 버린다. 넘지 않았으면(이내) 유지.
        # 프레임이 비어 있거나 ts가 크게 건너뛰어도 같은 식으로 처리됨 (rule_module.md "ts 처리")
        for track_id in [
            tid for tid, cand in self._candidates.items() if ts - cand.last_seen > self.track_lost_ms
        ]:
            del self._candidates[track_id]

        events = []
        for obj in eligible:
            track_id = obj["track_id"]
            if self.roi_id not in obj["roi_ids"]:
                # start 전에 ROI 밖으로 나가면 후보 폐기
                self._candidates.pop(track_id, None)
                continue
            if track_id in self._active:
                continue  # 같은 (track_id, roi_id, type)이 ACTIVE면 start를 또 내지 않음

            cand = self._candidates.get(track_id)
            if cand is None:
                cand = self._candidates[track_id] = _Candidate(first_in_roi=ts, last_seen=ts)
            cand.last_seen = ts

            if not self._update_entered_at(cand, ts):
                continue
            if ts - cand.entered_at >= self.min_ms:
                events.append(self._start(ts, ts_source, obj, cand))
                del self._candidates[track_id]
        return events

    def _update_entered_at(self, cand, ts):
        """시간대 규칙에 맞춰 cand.entered_at을 갱신한다. 시간대 밖이라 셀 수 없으면 False."""
        if self.schedule.always:
            cand.entered_at = cand.first_in_roi  # schedule이 null이면 실제 진입 시각
            return True
        window_start = self.schedule.window_start(ts)
        if window_start is None:
            # 시간대를 벗어나면 세던 후보를 버림. 실제 진입 시각(first_in_roi)은 남겨 두지만
            # 다음 시간대에서는 max()가 구간 시작 시각을 고르므로 그 시각부터 다시 셈 (윤수연 확인 12/8)
            cand.window_start = None
            cand.entered_at = None
            return False
        if cand.window_start != window_start:
            # 이 구간에서 처음 세는 프레임. 시간대 시작 전부터 ROI 안에 있던 대상은 구간 시작부터 셈.
            # 감시 시간 밖 체류를 침입 기록에서 빼서 entered_at 기준 재생 구간·클립이 길어지지 않게 함
            cand.window_start = window_start
            cand.entered_at = max(cand.first_in_roi, window_start)
        return True

    def _start(self, ts, ts_source, obj, cand):
        """후보를 ACTIVE로 올리고 start 이벤트 메시지를 만든다."""
        event_id = str(uuid.uuid4())
        self._active[obj["track_id"]] = _Active(
            event_id=event_id, entered_at=cand.entered_at, started_at=ts, seq=0
        )
        return {
            "event_id": event_id,
            "seq": 0,
            "camera_id": self.camera_id,
            "type": self.TYPE,
            "state": "start",
            "roi_id": self.roi_id,
            "track_id": obj["track_id"],
            "entered_at": cand.entered_at,
            "started_at": ts,
            "ts": ts,
            "ts_source": ts_source,
            "ended_at": None,
            "duration_ms": ts - cand.entered_at,
            "end_reason": None,
            "bbox": list(obj["bbox"]),
            "conf": obj["conf"],
            "rule": copy.deepcopy(self._rule_fields),
        }
