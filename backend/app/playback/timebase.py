"""엔진 UTC epoch 밀리초와 Playback RFC3339 시각 사이의 변환."""

from datetime import UTC, datetime, timedelta

from app.playback.ranges import Span

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MS = timedelta(milliseconds=1)


def playback_time(ts: int, offset_ms: int) -> str:
    """요청할 때만 카메라 보정값을 더해 UTC로 표기한다."""
    dt = EPOCH + (ts + offset_ms) * MS
    return dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def engine_span(start: str, duration: float, offset_ms: int) -> Span:
    """녹화 시작 시각과 초 단위 길이를 엔진 시간축의 반개구간으로 변환한다."""
    begin = datetime.fromisoformat(start)
    if begin.tzinfo is None:
        raise ValueError("Playback 시작 시각에 시간대가 없습니다.")
    # timedelta가 마이크로초로 반올림하면서 18.554251999999998 같은 길이의 실수 오차도 없어진다.
    end = begin + timedelta(seconds=duration)

    # 구간이 실제 녹화 안에 들어가도록 시작은 올리고 끝은 내린다.
    # 시작이 녹화보다 앞서면 /get이 직전 파일부터 읽어 404가 될 수 있다.
    start_ms = -((EPOCH - begin) // MS)
    end_ms = (end - EPOCH) // MS
    return Span(start_ms - offset_ms, end_ms - offset_ms)
