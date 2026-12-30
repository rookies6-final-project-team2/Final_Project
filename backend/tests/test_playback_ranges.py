"""이벤트 재생 범위와 녹화 구간 계산 검증. 모든 시각은 밀리초 단위다."""

from itertools import product

import pytest

from app.playback.ranges import Span, event_window, partition

WINDOW = Span(0, 60_000)
EPOCH_MS = 1_800_000_000_123


@pytest.mark.parametrize("entered,started,ended,expected", [
    pytest.param(10000, 10000, 25000, Span(0, 35000), id="W-01-intrusion"),
    pytest.param(10000, 10000, None, Span(0, 20000), id="W-02-active-intrusion"),
    pytest.param(10000, 40000, 50000, Span(0, 60000), id="W-03-loitering"),
    pytest.param(10000, 40000, None, Span(0, 50000), id="W-04-active-loitering"),
    pytest.param(10000, 10000, 10000, Span(0, 20000), id="W-05-instant"),
    pytest.param(10000, 40000, 610000, Span(0, 620000), id="W-06-long"),
    pytest.param(EPOCH_MS, EPOCH_MS + 30000, EPOCH_MS + 40567,
                 Span(EPOCH_MS - 10000, EPOCH_MS + 50567), id="W-07-epoch"),
])
def test_event_window(entered, started, ended, expected):
    assert event_window(entered, started, ended) == expected


def union(spans):
    """겹치거나 맞닿은 구간을 합친다. 재생 구간의 시간 합집합을 검증할 때만 쓴다."""
    merged = []
    for s in sorted(spans):
        if merged and s.start_at <= merged[-1].end_at:
            merged[-1] = Span(merged[-1].start_at, max(merged[-1].end_at, s.end_at))
        else:
            merged.append(s)
    return merged


def assert_partition(window, segments, gaps):
    for group in (segments, gaps):
        assert all(window.start_at <= s.start_at < s.end_at <= window.end_at for s in group)
        assert all(a < b for a, b in zip(group, group[1:]))
    # 재생 구간은 맞닿거나 겹칠 수 있지만 공백은 서로 떨어져 있어야 한다.
    assert all(a.end_at < b.start_at for a, b in zip(gaps, gaps[1:]))

    # 길이 합만 맞고 일부가 겹치거나 비어 있는 경우도 검출한다.
    spans = sorted(union(segments) + gaps)
    assert sum(s.end_at - s.start_at for s in spans) == window.end_at - window.start_at
    assert spans[0].start_at == window.start_at
    assert spans[-1].end_at == window.end_at
    assert all(a.end_at == b.start_at for a, b in zip(spans, spans[1:]))


@pytest.mark.parametrize("raw,expected", [
    pytest.param([(0, 60000)], [(0, 60000)], id="S-01-full"),
    pytest.param([(-10000, 70000)], [(0, 60000)], id="S-02-clip-both"),
    pytest.param([(-10000, 20000)], [(0, 20000)], id="S-03-clip-start"),
    pytest.param([(25000, 70000)], [(25000, 60000)], id="S-04-clip-end"),
    pytest.param([(0, 20000), (20000, 60000)], [(0, 20000), (20000, 60000)], id="S-05-touching"),
    pytest.param([(0, 30000), (20000, 60000)], [(0, 30000), (20000, 60000)], id="S-06-overlap"),
    pytest.param([(0, 60000), (10000, 20000)], [(0, 60000), (10000, 20000)], id="S-07-contained"),
    pytest.param([(0, 20000), (0, 20000)], [(0, 20000)], id="S-08-duplicate"),
    pytest.param([(25000, 60000), (0, 20000)], [(0, 20000), (25000, 60000)], id="S-09-reverse"),
    pytest.param([], [], id="S-10-empty"),
    pytest.param([(-10000, 0), (60000, 70000)], [], id="S-11-outside"),
    pytest.param([(20000, 20000)], [], id="S-12-zero"),
    pytest.param([(30000, 20000)], [], id="S-13-inverted"),
    pytest.param([(10000, 20000), (0, 10000), (2000, 12000), (0, 10000), (20000, 60000)],
                 [(0, 10000), (2000, 12000), (10000, 20000), (20000, 60000)], id="S-14-mixed"),
])
def test_segments(raw, expected):
    recordings = [Span(*pair) for pair in raw]
    original = recordings.copy()
    segments, gaps = partition(WINDOW, recordings)
    assert recordings == original
    assert segments == [Span(*pair) for pair in expected]
    assert partition(WINDOW, original[::-1]) == (segments, gaps)
    assert_partition(WINDOW, segments, gaps)


@pytest.mark.parametrize("raw,expected", [
    pytest.param([(0, 60000)], [], id="G-01-full"),
    pytest.param([], [(0, 60000)], id="G-02-empty"),
    pytest.param([(5000, 60000)], [(0, 5000)], id="G-03-leading"),
    pytest.param([(0, 50000)], [(50000, 60000)], id="G-04-trailing"),
    pytest.param([(0, 20000), (25000, 60000)], [(20000, 25000)], id="G-05-middle"),
    pytest.param([(5000, 50000)], [(0, 5000), (50000, 60000)], id="G-06-both"),
    pytest.param([(5000, 20000), (25000, 50000)],
                 [(0, 5000), (20000, 25000), (50000, 60000)], id="G-07-all"),
    pytest.param([(0, 20000), (20001, 60000)], [(20000, 20001)], id="G-08-one-ms"),
    pytest.param([(0, 10000), (15000, 20000), (30000, 60000)],
                 [(10000, 15000), (20000, 30000)], id="G-09-multiple"),
    pytest.param([(0, 20000), (20000, 60000)], [], id="G-10-touching"),
    pytest.param([(0, 40000), (10000, 20000), (45000, 60000)], [(40000, 45000)], id="G-11-contained"),
])
def test_gaps(raw, expected):
    segments, gaps = partition(WINDOW, [Span(*pair) for pair in raw])
    assert gaps == [Span(*pair) for pair in expected]
    assert_partition(WINDOW, segments, gaps)


def test_partition_exhaustive_small_window():
    """28개 후보에서 0~3개를 순서와 중복을 허용해 선택한 22,765개 조합을 비교한다."""
    window = Span(0, 4)
    candidates = [Span(a, b) for a in range(-1, 6) for b in range(a, 6)]
    for size in range(4):
        for raw in product(candidates, repeat=size):
            segments, gaps = partition(window, list(raw))
            assert_partition(window, segments, gaps)
            # 원본 경계: 범위로 자른 입력에서 빈 구간과 중복만 빠져야 한다.
            clipped = [(max(s.start_at, 0), min(s.end_at, 4)) for s in raw]
            assert segments == [Span(a, b) for a, b in sorted(set(clipped)) if a < b], raw
            # 계산 로직과 독립적으로 원본 녹화가 각 밀리초를 포함하는지 확인한다.
            for t in range(window.start_at, window.end_at):
                recorded = any(s.start_at <= t < s.end_at for s in raw)
                assert any(s.start_at <= t < s.end_at for s in segments) == recorded, (raw, t)
                assert any(s.start_at <= t < s.end_at for s in gaps) == (not recorded), (raw, t)
