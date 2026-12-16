// R-01 GET /cameras/{camera_id}/rois 응답 타입 (API 설계서 6장)
// 규칙(rules)의 키와 기본값은 이벤트 판정 정의서·MQTT 규격서 3.4절을 따르므로 여기서는 type만 정한다
// TODO(W-04): R-02 저장과 규칙 편집을 만들 때 rules 구조를 확정

/** [x, y], 영상 크기 대비 0~1 */
export type RoiPoint = [number, number]

/**
 * 카메라 공통 설정. 저장 전에는 common 자체가 null
 * min_conf는 관제 웹에서 보이지 않고 수정할 수 없어 R-01·R-02에 없다(백엔드 서버 설정값, API 설계서 6장 12/11)
 */
export interface RoiCommon {
  track_lost_ms: number | null
  cooldown_ms: number | null
}

/** ROI 규칙. schedule=null이면 항상 판정 */
export interface RoiRule {
  type: string
  [key: string]: unknown
}

export interface Roi {
  roi_id: string
  name: string
  /** 세 점 이상 */
  polygon: RoiPoint[]
  enabled: boolean
  rules: RoiRule[]
}

/** 엔진 적용 상태. 첫 상태를 받기 전에는 null */
export interface RoiApplied {
  /** file / mqtt / none */
  config_source: string
  config_version: number | null
}

export interface RoiConfig {
  camera_id: string
  /** 저장 전에는 config_version·updated_at·common이 null이고 rois=[] */
  config_version: number | null
  updated_at: number | null
  common: RoiCommon | null
  rois: Roi[]
  applied: RoiApplied | null
}
