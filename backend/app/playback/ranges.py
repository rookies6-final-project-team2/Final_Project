"""엔진의 UTC epoch 밀리초로 이벤트 재생 범위와 녹화 공백을 계산한다."""

from dataclasses import dataclass

PRE_ROLL_MS = 10_000
POST_ROLL_MS = 10_000


@dataclass(frozen=True, order=True)
class Span:
    """시작 시각을 포함하고 종료 시각을 제외하는 구간 [start_at, end_at)."""

    start_at: int
    end_at: int


def event_window(entered_at: int, started_at: int, ended_at: int | None) -> Span:
    """진입 전부터 종료 후까지 계산한다. 진행 중에는 발생 시각을 종료 기준으로 쓴다."""
    end = started_at if ended_at is None else ended_at
    return Span(entered_at - PRE_ROLL_MS, end + POST_ROLL_MS)


def partition(window: Span, recordings: list[Span]) -> tuple[list[Span], list[Span]]:
    """요청 범위 안의 재생 구간과 녹화가 없는 공백을 각각 시간순으로 반환한다.

    MediaMTX는 스트림이 바뀐 지점에서 /list 항목을 나누고 /get도 거기서 끊는다.
    시각이 맞닿거나 겹쳐도 이어서 재생할 수 없으므로 합치지 않는다. 같은 구간은 하나만 남긴다.
    """
    clipped = {
        Span(max(window.start_at, r.start_at), min(window.end_at, r.end_at)) for r in recordings
    }
    segments = sorted(s for s in clipped if s.start_at < s.end_at)

    gaps: list[Span] = []
    cursor = window.start_at
    for segment in segments:
        if cursor < segment.start_at:
            gaps.append(Span(cursor, segment.start_at))
        # 앞 구간에 포함된 짧은 구간이 cursor를 되돌리지 않게 한다.
        cursor = max(cursor, segment.end_at)
    if cursor < window.end_at:
        gaps.append(Span(cursor, window.end_at))
    return segments, gaps
