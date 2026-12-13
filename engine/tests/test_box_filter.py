"""box_filter.py 단위 테스트. 실행: engine/ 폴더에서 `python -m pytest tests -q`"""
from app.box_filter import nested_keep_indices

# 1280x720 프레임 기준 픽셀 좌표
BODY = [800, 280, 870, 450]      # 서 있는 사람 전체 박스
NARROW = [830, 285, 865, 440]    # 같은 사람 위의 좁은 박스 (BODY 안)
OTHER = [300, 300, 360, 470]     # 떨어진 다른 사람


def test_empty_and_single():
    assert nested_keep_indices([], []) == []
    assert nested_keep_indices([BODY], [0.6]) == [0]


def test_nested_box_lower_conf_dropped():
    assert nested_keep_indices([BODY, NARROW], [0.62, 0.40]) == [0]


def test_nested_box_higher_conf_kept_instead():
    # 좁은 박스의 conf가 더 높으면 좁은 박스를 남긴다 (conf 기준)
    assert nested_keep_indices([BODY, NARROW], [0.30, 0.55]) == [1]


def test_separate_people_kept_in_order():
    assert nested_keep_indices([OTHER, BODY, NARROW], [0.5, 0.7, 0.4]) == [0, 1]


def test_partial_overlap_below_threshold_kept():
    # 두 사람이 옆으로 조금 겹침: 작은 박스의 절반만 겹치면 둘 다 남김
    a = [800, 280, 870, 450]
    b = [835, 280, 905, 450]
    assert nested_keep_indices([a, b], [0.7, 0.6]) == [0, 1]


def test_threshold_boundary():
    # 작은 박스 면적의 정확히 80%가 겹치면 버림 (기준 이상)
    big = [0, 0, 100, 100]
    small = [20, 0, 70, 100]       # 면적 5000, 전부 겹침 → 1.0
    edge = [80, 0, 130, 100]       # 면적 5000, 겹침 20x100=2000 → 0.4
    assert nested_keep_indices([big, small, edge], [0.9, 0.5, 0.5]) == [0, 2]
    part = [-10, 0, 40, 100]       # 면적 5000, 겹침 40x100=4000 → 0.8
    assert nested_keep_indices([big, part], [0.9, 0.5]) == [0]
