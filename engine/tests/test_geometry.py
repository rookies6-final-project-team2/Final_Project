"""geometry.py 단위 테스트. 실행: engine/ 폴더에서 `python -m pytest tests -q`"""
import pytest

from app.rules.geometry import foot_point, point_in_polygon, roi_ids_for

# docs/interface/samples/roi_cam1.json 의 rois 값 (파일을 읽지 않고 직접 옮김)
ROIS = [
    {
        "roi_id": "roi-store",
        "polygon": [[0.3, 0.35], [0.75, 0.35], [0.75, 0.95], [0.3, 0.95]],
        "enabled": True,
    },
    {
        "roi_id": "roi-entrance",
        "polygon": [[0.05, 0.4], [0.25, 0.4], [0.25, 0.95], [0.05, 0.95]],
        "enabled": True,
    },
    {
        "roi_id": "roi-full",
        "polygon": [[0, 0], [1, 0], [1, 1], [0, 1]],
        "enabled": True,
    },
]

# 가운데 아래가 파인 ㄷ자 모양 오목 다각형 (꼭짓점 8개)
CONCAVE = [
    [0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.7, 1.0],
    [0.7, 0.4], [0.3, 0.4], [0.3, 1.0], [0.0, 1.0],
]


def test_foot_point_is_bottom_center():
    x, y = foot_point([0.4123, 0.3011, 0.4987, 0.882])
    assert x == pytest.approx(0.4555)
    assert y == pytest.approx(0.882)


def test_track7_in_store_and_full():
    # detections.json / event_start.json 의 track 7
    assert roi_ids_for([0.4123, 0.3011, 0.4987, 0.882], ROIS) == ["roi-store", "roi-full"]


def test_track9_in_entrance_and_full():
    # event_loitering_start.json 의 track 9, 기준점 (0.1404, 0.9033)
    bbox = [0.1105, 0.4012, 0.1702, 0.9033]
    assert foot_point(bbox) == pytest.approx((0.1404, 0.9033), abs=1e-4)
    assert roi_ids_for(bbox, ROIS) == ["roi-entrance", "roi-full"]


def test_point_on_edge_is_inside():
    # roi-store 왼쪽 변 x=0.30 위의 점
    assert point_in_polygon((0.30, 0.6), ROIS[0]["polygon"]) is True
    assert roi_ids_for([0.2, 0.3, 0.4, 0.6], ROIS) == ["roi-store", "roi-full"]


def test_point_on_vertex_is_inside():
    assert point_in_polygon((0.3, 0.35), ROIS[0]["polygon"]) is True


def test_point_outside_returns_empty_when_no_roi_matches():
    only_store_and_entrance = ROIS[:2]
    assert roi_ids_for([0.8, 0.5, 0.9, 0.6], only_store_and_entrance) == []


def test_point_outside_polygon():
    assert point_in_polygon((0.8, 0.5), ROIS[0]["polygon"]) is False
    assert point_in_polygon((0.5, 0.2), ROIS[0]["polygon"]) is False


def test_concave_polygon():
    assert point_in_polygon((0.1, 0.8), CONCAVE) is True    # 왼쪽 다리
    assert point_in_polygon((0.9, 0.8), CONCAVE) is True    # 오른쪽 다리
    assert point_in_polygon((0.5, 0.2), CONCAVE) is True    # 위쪽 몸통
    assert point_in_polygon((0.5, 0.8), CONCAVE) is False   # 파인 부분
    assert point_in_polygon((0.3, 0.8), CONCAVE) is True    # 파인 부분의 경계


def test_disabled_roi_is_included():
    rois = [dict(ROIS[0], enabled=False), ROIS[2]]
    assert roi_ids_for([0.4123, 0.3011, 0.4987, 0.882], rois) == ["roi-store", "roi-full"]


def test_roi_order_follows_input_order():
    reversed_rois = list(reversed(ROIS))
    assert roi_ids_for([0.4123, 0.3011, 0.4987, 0.882], reversed_rois) == ["roi-full", "roi-store"]


def test_degenerate_polygon_is_outside():
    assert point_in_polygon((0.5, 0.5), [[0, 0], [1, 1]]) is False
