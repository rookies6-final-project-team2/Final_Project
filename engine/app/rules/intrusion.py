"""
침입 판정 (start · update · end · 쿨다운)

기준: docs/interface/rule_module.md 2.2장(이벤트 필드), 3장(판정 규칙)
상태: 후보(PENDING) → 진행(ACTIVE) → end 후 쿨다운.
시계를 쓰지 않고 입력 ts(epoch ms)만 사용한다.

"본 대상"의 뜻: 이번 프레임 입력 중 track_id가 있고 conf >= min_conf 인 객체(engine.py가 걸러서 넘김).
진행 중 이벤트의 대상이 이런 객체로 나타나지 않으면 "안 보인 것"으로 센다(conf가 min_conf 아래로
떨어진 프레임 포함). ROI 밖에 있어도 본 것으로 센다.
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
        bounds = self._bounds(ts)
        return None if bounds is None else bounds[0]

    def window_end(self, ts):
        """ts가 속한 시간대 구간의 끝 시각(epoch ms). 자정을 넘는 구간은 시작한 날 기준. 없으면 None."""
        bounds = self._bounds(ts)
        return None if bounds is None else bounds[1]

    def _bounds(self, ts):
        """ts가 속한 시간대 구간의 (시작, 끝) 시각(epoch ms). 시간대 밖이거나 schedule이 null이면 None."""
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
                    return self._clock_ts(dt, start), self._clock_ts(dt, end)
            elif end < start:
                # 자정을 넘는 구간(22:00~07:00). 구간이 속한 요일은 시작한 날 기준으로 봄
                # (월요일 22:00 시작 구간의 화요일 02:00 은 days에 월요일이 있어야 함). 윤수연 확인 12/8
                if today in days and tod >= start:
                    return self._clock_ts(dt, start), self._clock_ts(dt + timedelta(days=1), end)
                if yesterday in days and tod < end:
                    return self._clock_ts(dt - timedelta(days=1), start), self._clock_ts(dt, end)
            # start == end 는 빈 구간으로 취급 (규칙 문서에 정의 없음)
        return None

    @staticmethod
    def _clock_ts(dt, clock_ms):
        """dt와 같은 날짜의 clock_ms(자정 기준 ms) 시각을 epoch ms로 돌려준다."""
        midnight = dt.replace(hour=0, minute=0, second=0, microsecond=0)
        return int((midnight + timedelta(milliseconds=clock_ms)).timestamp()) * 1000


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
    """진행 중(ACTIVE) 상태.

    seq: 마지막으로 낸 메시지의 seq
    last_msg_ts: 마지막 메시지(start 또는 update) ts. 다음 update 시점 계산용
    last_seen / last_bbox / last_conf: 대상을 마지막으로 본 프레임의 ts · bbox · conf (track_lost 용)
    outside_since: 기준점이 ROI 밖으로 나간 첫 프레임 ts. ROI 안에 있으면 None
    window_end: 마지막으로 시간대 안이던 프레임이 속한 구간의 끝 시각 (schedule_ended 의 ended_at). schedule이 null이면 None
    """

    event_id: str
    entered_at: int
    started_at: int
    seq: int
    last_msg_ts: int
    last_seen: int
    last_bbox: list
    last_conf: float
    outside_since: int = None
    window_end: int = None


class IntrusionRule:
    """ROI 하나에 붙은 침입 규칙 하나의 상태를 관리하고 start · update · end 이벤트를 만든다."""

    TYPE = "intrusion"

    def __init__(self, camera_id, roi_id, rule, common, update_interval_ms):
        """rule은 roi_config의 침입 규칙 설정, common은 카메라 공통 설정, update_interval_ms는 엔진 상수."""
        self.camera_id = camera_id
        self.roi_id = roi_id
        self.min_ms = rule["min_ms"]
        self.clear_ms = rule["clear_ms"]
        self.track_lost_ms = common["track_lost_ms"]
        self.cooldown_ms = common["cooldown_ms"]
        self.update_interval_ms = update_interval_ms
        self.schedule = Schedule(rule.get("schedule"))
        # 이벤트의 rule 필드: 판정에 실제로 쓴 값 전부 (판정별 키 + schedule + common 3개)
        self._rule_fields = copy.deepcopy(rule)
        for key in ("min_conf", "track_lost_ms", "cooldown_ms"):
            self._rule_fields[key] = common[key]
        self._candidates = {}  # track_id -> _Candidate
        self._active = {}  # track_id -> _Active
        self._cooldown_until = {}  # track_id -> 쿨다운이 끝나는 ts (이 ts부터 다시 후보를 만들 수 있음)

    def state_counts(self):
        """보관 중인 상태 개수(후보 · 진행 · 쿨다운). 상태가 계속 늘지 않는지 확인하는 용도."""
        return {
            "candidates": len(self._candidates),
            "active": len(self._active),
            "cooldowns": len(self._cooldown_until),
        }

    def step(self, ts, ts_source, eligible):
        """판정 대상 객체(track_id 있고 min_conf 이상)로 상태를 갱신하고 이번 프레임의 이벤트를 돌려준다.

        이벤트 순서는 track_id 오름차순으로 고정한다(ROI 순서는 engine.py가 규칙을 ROI 순서로 호출해 보장).
        """
        seen = {}
        for obj in eligible:
            seen.setdefault(obj["track_id"], obj)

        # 쿨다운이 끝난 상태는 지워 메모리가 계속 늘지 않게 함 (끝나는 ts부터 다시 후보 가능)
        for track_id in [tid for tid, until in self._cooldown_until.items() if until <= ts]:
            del self._cooldown_until[track_id]

        produced = []  # (track_id, event)

        # 1. 진행 중인 이벤트: update · end
        for track_id in sorted(self._active):
            event = self._step_active(track_id, ts, ts_source, seen.get(track_id))
            if event is not None:
                produced.append((track_id, event))

        # 2. 안 보인 지 track_lost_ms를 넘긴 후보는 버린다. 넘지 않았으면(이내) 유지.
        # 프레임이 비어 있거나 ts가 크게 건너뛰어도 같은 식으로 처리됨 (rule_module.md "ts 처리")
        for track_id in [
            tid for tid, cand in self._candidates.items() if ts - cand.last_seen > self.track_lost_ms
        ]:
            del self._candidates[track_id]

        # 3. 후보: start
        for track_id, obj in sorted(seen.items()):
            if track_id in self._active:
                continue  # 같은 (track_id, roi_id, type)이 ACTIVE면 start를 또 내지 않음
            if self.roi_id not in obj["roi_ids"]:
                # start 전에 ROI 밖으로 나가면 후보 폐기
                self._candidates.pop(track_id, None)
                continue
            if track_id in self._cooldown_until:
                continue  # 쿨다운 중에는 후보도 만들지 않음. 다른 track은 독립이라 영향 없음

            cand = self._candidates.get(track_id)
            if cand is None:
                cand = self._candidates[track_id] = _Candidate(first_in_roi=ts, last_seen=ts)
            cand.last_seen = ts

            if not self._update_entered_at(cand, ts):
                continue
            if ts - cand.entered_at >= self.min_ms:
                produced.append((track_id, self._start(ts, ts_source, obj, cand)))
                del self._candidates[track_id]

        # 같은 프레임의 update · end · start를 track_id 오름차순으로 합침 (같은 track이면 발생 순서 유지)
        produced.sort(key=lambda item: item[0])
        return [event for _track_id, event in produced]

    def _step_active(self, track_id, ts, ts_source, obj):
        """진행 중 이벤트 하나를 이번 프레임으로 갱신하고 update · end 메시지(없으면 None)를 돌려준다."""
        act = self._active[track_id]

        # 안 보인 시간이 track_lost_ms 이상이면 track_lost end.
        # "동안 안 보이면"(rule_module.md 3장)이라 같은 값에 도달한 프레임에서 바로 끝냄.
        # 시작 전 후보는 "이내 복귀 유지"(초과해야 폐기)와 기준이 달라 경계값에서 다르게 동작함. 윤수연 확인 필요
        # ended_at = 마지막으로 본 프레임 ts, 마지막 관측 이후 시간은 duration_ms에 넣지 않음
        if ts - act.last_seen >= self.track_lost_ms:
            return self._end(
                track_id, act, ts, ts_source, "track_lost",
                ended_at=act.last_seen, bbox=act.last_bbox, conf=act.last_conf,
            )

        # 진행 중 시간대가 끝나면 시간대 밖 첫 프레임에서 schedule_ended end.
        # ended_at = 구간의 끝 시각이라 감시 시간 밖 시간은 duration_ms에 들어가지 않음
        if not self.schedule.always:
            window_end = self.schedule.window_end(ts)
            if window_end is None:
                bbox, conf = (obj["bbox"], obj["conf"]) if obj is not None else (act.last_bbox, act.last_conf)
                return self._end(
                    track_id, act, ts, ts_source, "schedule_ended",
                    ended_at=act.window_end, bbox=bbox, conf=conf,
                )
            act.window_end = window_end

        if obj is None:
            # 이번 프레임에 대상이 없으면 bbox·conf를 채울 수 없으므로 update도 미룸 (track_lost 전까지)
            return None

        act.last_seen = ts
        act.last_bbox = list(obj["bbox"])
        act.last_conf = obj["conf"]

        if self.roi_id in obj["roi_ids"]:
            act.outside_since = None  # clear_ms 안에 돌아오면 ended_at 후보 취소, 같은 event_id로 계속
        else:
            if act.outside_since is None:
                act.outside_since = ts  # 나간 첫 프레임 = ended_at 후보
            if ts - act.outside_since >= self.clear_ms:
                return self._end(
                    track_id, act, ts, ts_source, "condition_cleared",
                    ended_at=act.outside_since, bbox=obj["bbox"], conf=obj["conf"],
                )

        # 밖으로 나가 있는 동안에도 update 주기가 되면 계속 발행
        if ts - act.last_msg_ts >= self.update_interval_ms:
            act.seq += 1
            act.last_msg_ts = ts
            return self._message(track_id, act, "update", ts, ts_source, obj["bbox"], obj["conf"])
        return None

    def _end(self, track_id, act, ts, ts_source, reason, ended_at, bbox, conf):
        """진행 중 이벤트를 닫고 쿨다운을 시작한 뒤 end 메시지를 돌려준다."""
        del self._active[track_id]
        act.seq += 1
        # 쿨다운은 end 메시지 ts부터 센다. 확인 필요: 문서는 "end 후"라고만 하며
        # ended_at 기준인지 end 메시지 ts 기준인지 정하지 않음 (condition_cleared는 둘이 clear_ms 차이)
        self._cooldown_until[track_id] = ts + self.cooldown_ms
        return self._message(
            track_id, act, "end", ts, ts_source, bbox, conf, ended_at=ended_at, end_reason=reason
        )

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
        track_id = obj["track_id"]
        act = self._active[track_id] = _Active(
            event_id=str(uuid.uuid4()), entered_at=cand.entered_at, started_at=ts, seq=0,
            last_msg_ts=ts, last_seen=ts, last_bbox=list(obj["bbox"]), last_conf=obj["conf"],
            window_end=self.schedule.window_end(ts),
        )
        return self._message(track_id, act, "start", ts, ts_source, obj["bbox"], obj["conf"])

    def _message(self, track_id, act, state, ts, ts_source, bbox, conf, ended_at=None, end_reason=None):
        """이벤트 메시지 1개를 만든다(rule_module.md 2.2). end의 duration_ms는 ended_at 기준."""
        until = ended_at if ended_at is not None else ts
        return {
            "event_id": act.event_id,
            "seq": act.seq,
            "camera_id": self.camera_id,
            "type": self.TYPE,
            "state": state,
            "roi_id": self.roi_id,
            "track_id": track_id,
            "entered_at": act.entered_at,
            "started_at": act.started_at,
            "ts": ts,
            "ts_source": ts_source,
            "ended_at": ended_at,
            "duration_ms": until - act.entered_at,
            "end_reason": end_reason,
            "bbox": list(bbox),
            "conf": conf,
            "rule": copy.deepcopy(self._rule_fields),
        }
