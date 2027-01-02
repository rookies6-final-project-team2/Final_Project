"""카메라 등록과 최초 조회에 사용하는 기본 ROI 설정."""

from copy import deepcopy

# 쓰러짐 규칙 임시 기본값 (12/17 결정, 4.3에서 확정. 판정 정의서 6.4, roi_cam2_fall_night.json과 같음)
# 1/2부터 쓰러짐은 탐지 모델 fall 클래스로 판정해 aspect_ratio_min을 뺌
FALL_RULE_DEFAULT = {"type": "fall", "hold_ms": 2000, "clear_ms": 3000, "schedule": None}

ROI_FULL = {
    "roi_id": "roi-full",
    "name": "화면 전체",
    "polygon": [[0, 0], [1, 0], [1, 1], [0, 1]],
    "enabled": True,
    "rules": [dict(FALL_RULE_DEFAULT)],
}


def default_roi_config() -> dict:
    """카메라 등록 시 기본 ROI 설정. 웹에서 처음 저장하기 전이라 버전·시각·공통 설정은 null."""
    return {
        "config_version": None,
        "updated_at": None,
        "common": None,
        "rois": [deepcopy(ROI_FULL)],
    }
