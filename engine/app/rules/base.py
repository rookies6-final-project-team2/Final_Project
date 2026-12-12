"""
규칙 공통 흐름 (BaseRule)

기준: docs/interface/rule_module.md 2.2장(이벤트 필드), 3장(판정 규칙)
상태: 후보(PENDING) → 진행(ACTIVE) → end 후 쿨다운.
시계를 쓰지 않고 입력 ts(epoch ms)만 사용한다.

규칙(침입·배회·쓰러짐)마다 다른 것은 "시작 전 후보 처리"와 "진행 중 조건"이라 서브클래스가
_check_candidate()와 _condition_holds()(기본: 기준점이 ROI 안)로 구현한다.
나머지(update · end 3종 · 쿨다운 · 메시지 조립 · 트랙 소실 · 시간대 기준 entered_at)는 여기서 한 번만 구현한다.
이 파일에는 규칙 종류(type)로 갈라지는 코드를 두지 않는다.

"본 대상"의 뜻: 이번 프레임 입력 중 track_id가 있고 conf >= min_conf 인 객체(engine.py가 걸러서 넘김).
진행 중 이벤트의 대상이 이런 객체로 나타나지 않으면 "안 보인 것"으로 센다(conf가 min_conf 아래로
떨어진 프레임 포함). ROI 밖에 있어도 본 것으로 센다.
"""
import copy
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass

from .schedule import Schedule


@dataclass
class Candidate:
    """시작 전(PENDING) 상태.

    first_in_roi: 기준점이 ROI에 들어온 실제 첫 프레임 ts (시간대 밖이어도 기록).
                  쓰러짐은 조건(ROI 안 + 비율)을 처음 만족한 프레임 ts
    last_seen: 마지막으로 본 프레임 ts
    window_start: 지금 세고 있는 시간대 구간의 시작 시각 (시간대 밖이거나 아직 안 셌으면 None)
    entered_at: 이벤트에 기록할 진입 시각 = max(first_in_roi, window_start) (세기 전에는 None)
    outside_since: 시작 전에 ROI 밖으로 나간 첫 프레임 ts. ROI 안에 있거나 쓰지 않는 규칙이면 None
    """

    first_in_roi: int
    last_seen: int
    window_start: int = None
    entered_at: int = None
    outside_since: int = None


@dataclass
class _Active:
    """진행 중(ACTIVE) 상태.

    seq: 마지막으로 낸 메시지의 seq
    last_msg_ts: 마지막 메시지(start 또는 update) ts. 다음 update 시점 계산용
    last_seen / last_bbox / last_conf: 대상을 마지막으로 본 프레임의 ts · bbox · conf (track_lost 용)
    outside_since: 진행 중 조건(_condition_holds)이 처음 깨진 프레임 ts. 침입·배회는 ROI 밖으로 나간 첫 프레임.
                   조건을 만족하고 있으면 None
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


class BaseRule(ABC):
    """ROI 하나에 붙은 규칙 하나의 진행 중 이벤트·쿨다운·메시지 조립을 관리하는 공통 클래스."""

    TYPE = None  # 서브클래스가 이벤트 type 문자열을 정한다 (예: "intrusion")

    def __init__(self, camera_id, roi_id, rule, common, update_interval_ms):
        """rule은 roi_config의 규칙 설정, common은 카메라 공통 설정, update_interval_ms는 엔진 상수."""
        self.camera_id = camera_id
        self.roi_id = roi_id
        self.clear_ms = rule["clear_ms"]
        self.track_lost_ms = common["track_lost_ms"]
        self.cooldown_ms = common["cooldown_ms"]
        self.update_interval_ms = update_interval_ms
        self.schedule = Schedule(rule.get("schedule"))
        # 이벤트의 rule 필드: 판정에 실제로 쓴 값 전부 (판정별 키 + schedule + common 3개)
        self._rule_fields = copy.deepcopy(rule)
        for key in ("min_conf", "track_lost_ms", "cooldown_ms"):
            self._rule_fields[key] = common[key]
        self._candidates = {}  # track_id -> Candidate
        self._active = {}  # track_id -> _Active
        self._cooldown_until = {}  # track_id -> 쿨다운이 끝나는 ts (이 ts부터 다시 후보를 만들 수 있음)
        self.frame_width = None  # 이번 프레임의 원본 해상도(px). step()이 프레임마다 갱신
        self.frame_height = None

    @abstractmethod
    def _check_candidate(self, ts, obj):
        """시작 전 후보를 처리한다. 객체(bbox·conf·roi_ids 포함) 전체를 받는다.

        후보 상태를 갱신하고, start 조건을 채웠으면 entered_at(int)을, 아니면 None을 돌려준다.
        진행 중이거나 쿨다운 중인 track은 이 메서드를 부르지 않는다.
        """

    def _expire_unseen(self, ts, cand):
        """이번 프레임에 안 보인 후보를 버릴지 정한다. 기본은 False(track_lost_ms 규칙만 적용).

        track_lost_ms 검사는 이 훅과 상관없이 항상 먼저 적용된다.
        """
        return False

    def _condition_holds(self, obj):
        """진행 중 이벤트의 조건을 이번 프레임 객체가 만족하는지. 기본은 기준점이 이 ROI 안인지.

        조건이 깨진 상태가 clear_ms 이상 이어지면 condition_cleared로 end한다(ended_at = 처음 깨진 프레임).
        """
        return self.roi_id in obj["roi_ids"]

    def state_counts(self):
        """보관 중인 상태 개수(후보 · 진행 · 쿨다운). 상태가 계속 늘지 않는지 확인하는 용도."""
        return {
            "candidates": len(self._candidates),
            "active": len(self._active),
            "cooldowns": len(self._cooldown_until),
        }

    def step(self, ts, ts_source, eligible, width=None, height=None):
        """판정 대상 객체(track_id 있고 min_conf 이상)로 상태를 갱신하고 이번 프레임의 이벤트를 돌려준다.

        width·height는 이번 프레임의 원본 해상도(px, FrameInput). 픽셀 기준 계산이 필요한 규칙(쓰러짐)이
        self.frame_width·self.frame_height로 읽는다. 해상도는 재연결 뒤 바뀔 수 있어 프레임마다 받는다.
        이벤트 순서는 track_id 오름차순으로 고정한다(ROI 순서는 engine.py가 규칙을 ROI 순서로 호출해 보장).
        """
        self.frame_width = width
        self.frame_height = height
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
        # 이번 프레임에 안 보인 후보는 규칙별 훅(_expire_unseen)으로도 버릴 수 있음 (배회: 밖에서 clear_ms 경과)
        for track_id in [
            tid for tid, cand in self._candidates.items()
            if ts - cand.last_seen > self.track_lost_ms
            or (tid not in seen and self._expire_unseen(ts, cand))
        ]:
            del self._candidates[track_id]

        # 3. 후보: start. 규칙마다 다른 부분은 _check_candidate 하나뿐
        for track_id, obj in sorted(seen.items()):
            if track_id in self._active:
                continue  # 같은 (track_id, roi_id, type)이 ACTIVE면 start를 또 내지 않음
            if track_id in self._cooldown_until:
                continue  # 쿨다운 중에는 후보도 만들지 않음. 다른 track은 독립이라 영향 없음
            entered_at = self._check_candidate(ts, obj)
            if entered_at is not None:
                self._candidates.pop(track_id, None)
                produced.append((track_id, self._start(ts, ts_source, obj, entered_at)))

        # 같은 프레임의 update · end · start를 track_id 오름차순으로 합침 (같은 track이면 발생 순서 유지)
        produced.sort(key=lambda item: item[0])
        return [event for _track_id, event in produced]

    def _touch_candidate(self, track_id, ts):
        """track의 후보를 가져오거나 새로 만들고, 마지막으로 본 시각(last_seen)을 ts로 갱신한다."""
        cand = self._candidates.get(track_id)
        if cand is None:
            cand = self._candidates[track_id] = Candidate(first_in_roi=ts, last_seen=ts)
        cand.last_seen = ts
        return cand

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

    def _step_active(self, track_id, ts, ts_source, obj):
        """진행 중 이벤트 하나를 이번 프레임으로 갱신하고 update · end 메시지(없으면 None)를 돌려준다."""
        act = self._active[track_id]

        # 안 보인 시간이 track_lost_ms 이상이면 track_lost end.
        # "동안 안 보이면"(rule_module.md 3장)이라 같은 값에 도달한 프레임에서 바로 끝냄.
        # 시작 전 후보는 "이내 복귀 유지"(초과해야 폐기)라 경계값에서 다르게 동작함.
        # 근거: 판정 정의서 6.0 추적 끊김(≥)·시작 전 트랙 소실(≤ 유지, 초과 폐기), 12/09 확정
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

        if self._condition_holds(obj):
            act.outside_since = None  # clear_ms 안에 돌아오면 ended_at 후보 취소, 같은 event_id로 계속
        else:
            if act.outside_since is None:
                act.outside_since = ts  # 조건이 깨진(나간) 첫 프레임 = ended_at 후보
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
        # 쿨다운은 ended_at이 아니라 end 메시지 ts부터 센다(condition_cleared에서 clear_ms만큼 짧아지지 않게).
        # 근거: rule_module.md 3장 쿨다운 · 판정 정의서 6.0 쿨다운, 12/09 확정
        self._cooldown_until[track_id] = ts + self.cooldown_ms
        return self._message(
            track_id, act, "end", ts, ts_source, bbox, conf, ended_at=ended_at, end_reason=reason
        )

    def _start(self, ts, ts_source, obj, entered_at):
        """후보를 ACTIVE로 올리고 start 이벤트 메시지를 만든다."""
        track_id = obj["track_id"]
        act = self._active[track_id] = _Active(
            event_id=str(uuid.uuid4()), entered_at=entered_at, started_at=ts, seq=0,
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

    def close_all(self, ts, ts_source, reason):
        """진행 중 이벤트를 모두 end로 닫는다(엔진 정상 종료 engine_stop 등). 판정 상태는 더 갱신하지 않는다.

        ended_at = 이 메시지의 ts (MQTT 규격서 3.2 config_changed · engine_stop). bbox · conf는 마지막으로 본 값.
        이벤트 순서는 step()과 같이 track_id 오름차순.
        """
        return [
            self._end(
                track_id, self._active[track_id], ts, ts_source, reason,
                ended_at=ts, bbox=self._active[track_id].last_bbox, conf=self._active[track_id].last_conf,
            )
            for track_id in sorted(self._active)
        ]
