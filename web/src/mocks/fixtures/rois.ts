import type { Roi, RoiConfig } from '../../types/roi.ts'

// R-01 mock 초기값 (API 설계서 6장). 저장(R-02)한 값은 handlers/rois.ts의 탭 안 저장소에 둔다
// cam1의 roi-store·roi-entrance·roi-full 좌표는 backend/app/mock.py(W-03 개발용 조회 서버)와 같게 둔다
// 규칙은 화면에서 만들 수 있는 모양에 맞춰 침입과 이탈을 늘 함께 둔다
// 화면 확인용 추가 데이터 (원본 mock 아님): cam2의 roi-display. 이벤트 mock(fixtures/events.ts)이 이 ROI를 쓴다
// common은 화면설계서 W-04 "저장 전 초기값"의 판정 정의서 기본값(추적 유지 1.5초, 재알림 대기 10초)
// min_conf는 R-01에 넣지 않는다(백엔드 서버 설정값, API 설계서 6장 12/11)

const COMMON = { track_lost_ms: 1500, cooldown_ms: 10000 }

const INTRUSION = { type: 'intrusion', min_ms: 1000, clear_ms: 2000, schedule: null }
const LOITERING = { type: 'loitering', dwell_ms: 30000, clear_ms: 3000, schedule: null }
const LEAVING = { type: 'leaving', requires: 'intrusion', lookback_ms: 600_000, schedule: null }

/**
 * 카메라 등록 시 백엔드가 만드는 화면 전체 ROI (API 설계서 6장)
 * 쓰러짐 판정 키(aspect_ratio_min·hold_ms·clear_ms)는 일부러 넣지 않는다. 키가 없는 규칙을 화면이
 * 임시 기본값(1.2, 2초, 3초)으로 채우는지 보려는 것이다(판정 정의서 6.4, 12/17 결정)
 */
export const ROI_FULL: Roi = {
  roi_id: 'roi-full',
  name: '화면 전체',
  polygon: [
    [0, 0],
    [1, 0],
    [1, 1],
    [0, 1],
  ],
  enabled: true,
  rules: [{ type: 'fall', schedule: null }],
}

export const mockRoiConfigs: Record<string, RoiConfig> = {
  cam1: {
    camera_id: 'cam1',
    config_version: 1,
    updated_at: 1795440000000,
    common: COMMON,
    rois: [
      {
        roi_id: 'roi-store',
        name: '매장 내부',
        polygon: [
          [0.15, 0.52],
          [0.64, 0.52],
          [0.72, 0.88],
          [0.15, 0.88],
        ],
        enabled: true,
        rules: [INTRUSION, LEAVING, LOITERING],
      },
      {
        roi_id: 'roi-entrance',
        name: '출입구',
        polygon: [
          [0.05, 0.4],
          [0.25, 0.4],
          [0.25, 0.95],
          [0.05, 0.95],
        ],
        enabled: true,
        rules: [INTRUSION, LEAVING, LOITERING],
      },
      ROI_FULL,
    ],
    applied: null,
  },
  cam2: {
    camera_id: 'cam2',
    config_version: 1,
    updated_at: 1795440000000,
    common: COMMON,
    rois: [
      {
        roi_id: 'roi-display',
        name: '진열대 앞',
        polygon: [
          [0.35, 0.45],
          [0.8, 0.45],
          [0.85, 0.9],
          [0.3, 0.9],
        ],
        enabled: true,
        rules: [INTRUSION, LEAVING, LOITERING],
      },
      ROI_FULL,
    ],
    applied: null,
  },
}

/**
 * 저장 전 상태 (API 설계서 6장 12/10): config_version·updated_at·common은 null, rois는 roi-full 하나
 * 화면 확인용: 콘솔 __mockRoi.reset(cameraId)로 쓴다 (handlers/rois.ts)
 */
export function unsavedRoiConfig(cameraId: string): RoiConfig {
  return {
    camera_id: cameraId,
    config_version: null,
    updated_at: null,
    common: null,
    rois: [structuredClone(ROI_FULL)],
    applied: null,
  }
}
