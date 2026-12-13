"""같은 사람 위에 겹쳐 잡힌 박스(중복 박스) 제거.

YOLO NMS는 IoU로 겹침을 보므로, 큰 박스 안에 들어간 좁은 박스(몸 일부만 잡은 박스)는
IoU가 낮아 남는다. 이 박스가 추적기에서 짧은 트랙이 되어 침입 이벤트를 따로 만들고,
메인 트랙의 ID를 가져가기도 한다(12/13 시연 영상 trespass03, RTX 4060 Ti 시험).

작은 박스 면적 중 큰 박스와 겹치는 비율(IoS, intersection over smaller)이
기준 이상이면 두 박스를 같은 사람으로 보고 conf가 낮은 박스를 버린다.
"""
import numpy as np

# 작은 박스의 이 비율 이상이 다른 박스 안에 있으면 중복으로 본다
NESTED_IOS = 0.8


def nested_keep_indices(xyxy, conf, ios_thr=NESTED_IOS):
    """남길 박스의 순번 목록(원래 순서 유지)을 돌려준다.

    xyxy: (N, 4) 픽셀 좌표 [x1, y1, x2, y2], conf: (N,) 신뢰도.
    conf가 높은 박스부터 남기고, 이미 남긴 박스와 IoS가 ios_thr 이상인 박스는 버린다.
    서로 다른 사람이 앞뒤로 크게 겹친 경우도 하나로 합쳐질 수 있다(알려진 한계).
    """
    xyxy = np.asarray(xyxy, dtype=float).reshape(-1, 4)
    conf = np.asarray(conf, dtype=float).reshape(-1)
    n = len(xyxy)
    if n < 2:
        return list(range(n))
    area = np.clip(xyxy[:, 2] - xyxy[:, 0], 0, None) * np.clip(xyxy[:, 3] - xyxy[:, 1], 0, None)
    kept = []
    # conf 내림차순, 같으면 원래 순번이 앞선 박스를 먼저
    for i in sorted(range(n), key=lambda k: (-conf[k], k)):
        drop = False
        for j in kept:
            iw = min(xyxy[i, 2], xyxy[j, 2]) - max(xyxy[i, 0], xyxy[j, 0])
            ih = min(xyxy[i, 3], xyxy[j, 3]) - max(xyxy[i, 1], xyxy[j, 1])
            if iw <= 0 or ih <= 0:
                continue
            smaller = min(area[i], area[j])
            if smaller > 0 and iw * ih / smaller >= ios_thr:
                drop = True
                break
        if not drop:
            kept.append(i)
    return sorted(kept)
