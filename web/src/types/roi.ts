// R-01 GET·R-02 PUT /cameras/{camera_id}/rois 타입 (API 설계서 6장)
// 규칙(rules)의 키와 기본값은 이벤트 판정 정의서 3.2·6장과 MQTT 규격서 3.4절을 따른다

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

/** 시간대 창. days는 1=월 ~ 7=일, start·end는 "HH:MM". end가 start보다 이르면 다음 날까지 (판정 정의서 3.2) */
export interface RoiScheduleWindow {
  days: number[]
  start: string
  end: string
}

/** 판정 시간대. tz는 IANA 시간대(Asia/Seoul) */
export interface RoiSchedule {
  tz: string
  windows: RoiScheduleWindow[]
}

/**
 * ROI 규칙. type과 판정별 키(판정 정의서 6.1~6.4). schedule이 null이거나 없으면 항상 판정
 * 문서는 빠진 키에 엔진이 기본값을 쓴다고 하지만(판정 정의서 3.2, MQTT 규격서 3.4) 쓰러짐은 키가 없으면 판정하지 않아 화면이 채워 보낸다(lib/roiRules.ts)
 * 모르는 유형·키는 받은 그대로 다시 보낸다
 */
export interface RoiRule {
  /** intrusion / loitering / leaving / fall. 그 밖의 값도 올 수 있다 */
  type: string
  schedule?: RoiSchedule | null
  /** 침입: ROI 안에 이 시간 이상 있으면 침입 */
  min_ms?: number
  /** 침입·배회·쓰러짐: 조건이 깨진 뒤 이 시간이 지나야 종료 */
  clear_ms?: number
  /** 배회: 기준 체류 시간. 10초~10분(10000~600000) */
  dwell_ms?: number
  /** 이탈: 선행 이벤트 종류("intrusion") */
  requires?: string
  /** 이탈: 선행 침입을 찾는 기간 */
  lookback_ms?: number
  /** 쓰러짐: 누운 자세가 이 시간 이상 이어지면 쓰러짐 */
  hold_ms?: number
  /** 쓰러짐: bbox 가로/세로 비율 기준(실험값, 화면에 표시하지 않음) */
  aspect_ratio_min?: number
  [key: string]: unknown
}

export interface Roi {
  /** 카메라 안에서 유일. [a-z0-9-]+ */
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

/** R-01 응답 · R-02 성공 응답 */
export interface RoiConfig {
  camera_id: string
  /** 저장 전에는 config_version·updated_at·common이 null이고 rois에는 roi-full 하나만 있다 (API 설계서 6장 12/10) */
  config_version: number | null
  updated_at: number | null
  common: RoiCommon | null
  rois: Roi[]
  applied: RoiApplied | null
}

/** R-02 요청. config_version은 편집 기준 버전(처음 저장이면 null). 다르면 409 CONFIG_CONFLICT */
export interface RoiSaveRequest {
  config_version: number | null
  common: { track_lost_ms: number; cooldown_ms: number }
  rois: Roi[]
}
