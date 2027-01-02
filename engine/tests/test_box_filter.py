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


def test_side_shifted_same_height_dropped():
    # 12/13 시험의 남은 중복 박스: 높이는 같고 옆으로 반쯤 밀림 (IoS 0.5, 세로 겹침 1.0)
    a = [800, 280, 870, 450]
    b = [835, 280, 905, 450]
    assert nested_keep_indices([a, b], [0.7, 0.6]) == [0]


def test_trespass03_pair_dropped():
    # 12/13 detections 실측 쌍(정규화 좌표 그대로): IoS 0.31, 세로 겹침 0.94
    a = [0.623, 0.4596, 0.6492, 0.6112]
    b = [0.6406, 0.4437, 0.673, 0.6027]
    assert nested_keep_indices([a, b], [0.46, 0.43]) == [0]


def test_side_by_side_small_overlap_kept():
    # 나란히 선 두 사람이 조금 겹침: IoS 0.2 → 둘 다 남김
    a = [800, 280, 870, 450]
    b = [856, 280, 926, 450]
    assert nested_keep_indices([a, b], [0.7, 0.6]) == [0, 1]


def test_occluded_person_at_different_depth_kept():
    # 앞사람(아래로 더 내려옴)이 뒷사람을 가림: IoS 0.5지만 세로 겹침 0.71 → 둘 다 남김
    back = [800, 280, 870, 450]
    front = [820, 330, 900, 560]
    assert nested_keep_indices([back, front], [0.6, 0.8]) == [0, 1]


def test_threshold_boundary():
    big = [0, 0, 100, 100]
    # IoS 정확히 0.3 (가로 15/50), 세로 겹침 1.0 → 버림 (기준 이상)
    assert nested_keep_indices([big, [85, 0, 135, 100]], [0.9, 0.5]) == [0]
    # IoS 0.28 → 남김
    assert nested_keep_indices([big, [86, 0, 136, 100]], [0.9, 0.5]) == [0, 1]
    # 세로로 어긋난 박스: 세로 겹침 정확히 0.8(IoS 0.8) → 버림 / 0.79 → 남김
    assert nested_keep_indices([big, [20, 20, 60, 120]], [0.9, 0.5]) == [0]
    assert nested_keep_indices([big, [20, 21, 60, 121]], [0.9, 0.5]) == [0, 1]


def test_priority_keeps_fall_over_higher_conf_person():
    # v7: 쓰러진 사람 위에 person(conf 높음) · fall 박스가 함께 나오면 fall을 남긴다(1/2)
    person = [100, 300, 300, 400]
    fall = [105, 305, 295, 400]
    assert nested_keep_indices([person, fall], [0.8, 0.5]) == [0]
    assert nested_keep_indices([person, fall], [0.8, 0.5], priority=[0, 1]) == [1]


def test_priority_does_not_merge_separate_people():
    # 떨어진 두 사람은 priority와 상관없이 둘 다 남긴다
    assert nested_keep_indices([[0, 0, 50, 100], [200, 0, 250, 100]], [0.9, 0.3], priority=[0, 1]) == [0, 1]
