"""카메라 시드 (멱등). cam1~cam4를 화면 전체 ROI(roi-full) + 쓰러짐 규칙과 함께 등록한다.

    cd backend && python -m app.db.seed

기준: 데이터베이스 설계서 v0.7 보완 2.1 (2026-12-10). 카메라 등록 API는 없고 이 스크립트로만 만든다.
- roi_config는 roi-full과 쓰러짐 규칙만 담고 config_version·updated_at·common은 null이다.
  쓰러짐 규칙은 실험 전 임시 기본값(비율 1.2, 유지 2초, 종료 3초)을 넣는다. 12/14 시연(roi_cam2_fall_night.json)과
  같은 값이고, 엔진은 이 키가 없으면 ROI 설정 전체를 무효로 본다(12/17 결정, 이벤트 판정 정의서 6.4).
- cctv/{camera_id}/config/roi로 발행하지 않는다. 웹에서 저장하기 전까지 엔진은 로컬 파일 설정으로 동작한다.
- 이미 있는 camera_id 행은 건드리지 않는다(ON CONFLICT DO NOTHING). 다시 실행해도 웹에서 저장한 roi_config를 덮어쓰지 않는다.
"""

import asyncio
import logging

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from app.config import database_url
from app.db.models import Camera

log = logging.getLogger(__name__)

CAMERAS = [
    {"camera_id": "cam1", "name": "가상 카메라 1", "site": "본관 앞 광장", "is_ir": False},
    # 12/14: 중간 발표 시연에서 cam2는 야간 IR 쓰러짐 데이터셋 영상을 반복 송출한다(compose.demo.yaml).
    # 실습실 테스트 카메라로 되돌릴 때는 name "실습실 테스트 카메라", site "실습실", is_ir False
    {"camera_id": "cam2", "name": "가상 카메라 2", "site": "야간 거리(IR)", "is_ir": True},
    # 12/16: 교육장 IP 카메라. ROI 파일은 서버에서 화면을 받은 뒤 따로 추가한다
    {"camera_id": "cam3", "name": "교육장 출입구", "site": "교육장", "is_ir": False},
    {"camera_id": "cam4", "name": "교육장 실내", "site": "교육장", "is_ir": False},
]

# 쓰러짐 규칙 임시 기본값 (12/17 결정, 실험 후 확정 전까지. 판정 정의서 6.4, roi_cam2_fall_night.json과 같음)
FALL_RULE_DEFAULT = {"type": "fall", "aspect_ratio_min": 1.2, "hold_ms": 2000, "clear_ms": 3000, "schedule": None}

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
        "rois": [ROI_FULL],
    }


async def seed_cameras(conn: AsyncConnection) -> list[str]:
    """없는 카메라만 넣고, 새로 넣은 camera_id 목록을 돌려준다."""
    rows = [
        {**c, "stream_path": c["camera_id"], "roi_config": default_roi_config()}
        for c in CAMERAS
    ]
    stmt = (
        insert(Camera)
        .values(rows)
        .on_conflict_do_nothing(index_elements=[Camera.camera_id])
        .returning(Camera.camera_id)
    )
    result = await conn.execute(stmt)
    return [r[0] for r in result]


async def main() -> None:
    engine = create_async_engine(database_url())
    try:
        async with engine.begin() as conn:
            created = await seed_cameras(conn)
    finally:
        await engine.dispose()
    skipped = [c["camera_id"] for c in CAMERAS if c["camera_id"] not in created]
    log.info("카메라 시드: 추가 %s, 이미 있음 %s", created or "-", skipped or "-")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(main())
