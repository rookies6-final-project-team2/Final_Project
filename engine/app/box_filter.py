"""같은 사람 위에 겹쳐 잡힌 박스(중복 박스) 제거.

YOLO 출력에는 한 사람 위에 박스가 하나 더 잡히는 경우가 있다. 큰 박스 안의 좁은 박스,
또는 높이는 같고 옆으로 반쯤 밀린 박스다. 이 박스가 추적기에서 짧은 트랙이 되어 침입 이벤트를
따로 만들고, 메인 트랙의 ID를 가져가기도 한다(12/13 시연 영상 trespass03, RTX 4060 Ti 시험).
겹침이 IoU 0.2~0.5 수준이라 IoU 기준 NMS로는 남는다.

두 박스가 아래 두 조건을 모두 만족하면 같은 사람으로 보고 conf가 낮은 박스를 버린다.
  1) IoS(작은 박스 면적 중 겹치는 비율) >= ios_thr
  2) 세로 겹침(두 박스의 y 구간이 겹치는 길이 / 짧은 박스 높이) >= v_thr
12/13 시험에서 남은 중복 박스 쌍은 IoS 0.3~0.8, 세로 겹침 0.9 이상이었다.
조건 2는 앞뒤로 서서 가려진 다른 사람(발 위치가 달라 세로 구간이 어긋남)을 지키기 위한 것이다.

v7(person · fall 2클래스)은 쓰러진 사람 위에 person · fall 박스를 함께 낼 때가 있다. priority를 주면
같은 사람으로 본 박스 중 priority가 높은 박스(fall)를 conf보다 먼저 남긴다. conf만 보면 person 박스가
남는 프레임마다 fall 조건이 깨져 hold_ms를 채우지 못한다(1/2).
"""
import numpy as np

# 작은 박스 면적 중 이 비율 이상이 다른 박스와 겹치고
DUP_IOS = 0.3
# 두 박스의 세로 구간이 짧은 박스 높이의 이 비율 이상 겹치면 같은 사람으로 본다
DUP_V_OVERLAP = 0.8


def nested_keep_indices(xyxy, conf, ios_thr=DUP_IOS, v_thr=DUP_V_OVERLAP, priority=None):
    """남길 박스의 순번 목록(원래 순서 유지)을 돌려준다.

    xyxy: (N, 4) 픽셀 좌표 [x1, y1, x2, y2], conf: (N,) 신뢰도, priority: (N,) 우선순위(없으면 모두 0).
    priority가 높은 박스, 같으면 conf가 높은 박스부터 남기고, 이미 남긴 박스와 같은 사람으로 판단된 박스는 버린다.
    같은 깊이에서 나란히 붙어 서서 많이 겹친 두 사람은 하나로 합쳐질 수 있다(알려진 한계).
    """
    xyxy = np.asarray(xyxy, dtype=float).reshape(-1, 4)
    conf = np.asarray(conf, dtype=float).reshape(-1)
    n = len(xyxy)
    prio = np.zeros(n) if priority is None else np.asarray(priority, dtype=float).reshape(-1)
    if n < 2:
        return list(range(n))
    w = np.clip(xyxy[:, 2] - xyxy[:, 0], 0, None)
    h = np.clip(xyxy[:, 3] - xyxy[:, 1], 0, None)
    area = w * h
    kept = []
    # priority 내림차순, conf 내림차순, 같으면 원래 순번이 앞선 박스를 먼저
    for i in sorted(range(n), key=lambda k: (-prio[k], -conf[k], k)):
        drop = False
        for j in kept:
            iw = min(xyxy[i, 2], xyxy[j, 2]) - max(xyxy[i, 0], xyxy[j, 0])
            ih = min(xyxy[i, 3], xyxy[j, 3]) - max(xyxy[i, 1], xyxy[j, 1])
            if iw <= 0 or ih <= 0:
                continue
            smaller = min(area[i], area[j])
            shorter = min(h[i], h[j])
            if smaller > 0 and shorter > 0 and iw * ih / smaller >= ios_thr and ih / shorter >= v_thr:
                drop = True
                break
        if not drop:
            kept.append(i)
    return sorted(kept)
