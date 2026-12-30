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
    """요청 범위 안에서 연속 녹화 구간과 공백을 각각 시간순으로 반환한다."""
    segments: list[Span] = []
    for recording in sorted(recordings):
        start = max(window.start_at, recording.start_at)
        end = min(window.end_at, recording.end_at)
        if start >= end:
            continue

        # 맞닿은 녹화는 합치되 1ms라도 떨어져 있으면 공백으로 남긴다.
        if segments and start <= segments[-1].end_at:
            previous = segments[-1]
            segments[-1] = Span(previous.start_at, max(previous.end_at, end))
        else:
            segments.append(Span(start, end))

    gaps: list[Span] = []
    cursor = window.start_at
    for segment in segments:
        if cursor < segment.start_at:
            gaps.append(Span(cursor, segment.start_at))
        cursor = segment.end_at
    if cursor < window.end_at:
        gaps.append(Span(cursor, window.end_at))
    return segments, gaps
