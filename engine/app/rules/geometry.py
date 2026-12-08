"""
ROI 판정용 기하 함수 (순수 Python, numpy 미사용)

좌표는 모두 정규화(0~1), 원점은 화면 왼쪽 위.
기준: docs/interface/rule_module.md 3장 "기준점"
"""

# 경계 판정 허용 오차. 1e-9: 정규화 좌표(0~1)에서 float 연산 오차(약 1e-16)보다 충분히 크고,
# 1280x720 한 픽셀(약 1e-3)보다 훨씬 작아 실제 위치 판정에는 영향이 없는 값
EPS = 1e-9


def foot_point(bbox):
    """정규화 bbox [x1, y1, x2, y2]의 하단 중심 ((x1+x2)/2, y2)를 돌려준다."""
    # 하단 중심을 쓰는 이유: ROI는 바닥 영역을 그린 것이라 사람이 바닥에 닿는 발 위치가
    # bbox 중심보다 ROI 안팎 판정에 가깝다. 하단 두 점 등 세부 규칙은 TC-16 실험 후(4.3) 선택
    x1, _y1, x2, y2 = bbox
    return ((x1 + x2) / 2, y2)


def _on_segment(point, a, b):
    """점이 선분 ab 위에 있으면 True (허용 오차 EPS)."""
    px, py = point
    ax, ay = a
    bx, by = b
    cross = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
    # 외적은 평행사변형 넓이(선분 길이 x 점과 선분의 거리)라, 길이로 나눠 거리 단위로 비교
    length = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
    if length == 0:
        return abs(px - ax) <= EPS and abs(py - ay) <= EPS
    if abs(cross) / length > EPS:
        return False
    return (
        min(ax, bx) - EPS <= px <= max(ax, bx) + EPS
        and min(ay, by) - EPS <= py <= max(ay, by) + EPS
    )


def point_in_polygon(point, polygon):
    """점이 다각형 안(경계 위 포함)이면 True. 볼록·오목 모두 지원."""
    n = len(polygon)
    if n < 3:
        return False

    # 경계 위는 안으로 취급 (rule_module.md 3장)
    for i in range(n):
        if _on_segment(point, polygon[i], polygon[(i + 1) % n]):
            return True

    # ray casting: 점에서 오른쪽(+x)으로 쏜 반직선과 교차하는 변 수가 홀수면 안
    px, py = point
    inside = False
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        if (y1 > py) != (y2 > py):
            x_cross = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            if px < x_cross:
                inside = not inside
    return inside


def roi_ids_for(bbox, rois):
    """기준점이 들어간 ROI의 roi_id 목록을 rois 순서대로 돌려준다 (enabled false 포함)."""
    # enabled 여부는 여기서 보지 않음: rule_module.md 2.2 "enabled: false 포함" 규칙.
    # 이벤트 판정에서 enabled를 걸러내는 일은 호출하는 쪽의 몫
    point = foot_point(bbox)
    return [roi["roi_id"] for roi in rois if point_in_polygon(point, roi["polygon"])]
