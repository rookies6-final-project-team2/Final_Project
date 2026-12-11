"""
판정 시간대(schedule) 계산

기준: docs/interface/rule_module.md 3장 "시간대" · "시각 필드".
시계를 쓰지 않고 입력 ts(epoch ms)만 사용한다.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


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
