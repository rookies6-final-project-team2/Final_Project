// E-02 이벤트 상세 타입 (API 설계서 7.2)
// 시각은 UTC epoch 밀리초. 구조가 문서에 정해지지 않은 필드(rule, appearance, reasons, timeline)는 unknown으로 둔다
// TODO(문서 확인, #85): rule·appearance·reasons·timeline 구조는 VLM 입출력 명세 v0.8·엔진 규칙 설정으로 확정
import type {
  ClipAssessmentStatus,
  DispatchStatus,
  EventState,
  EventType,
  OperatorLabel,
  Priority,
  QuickStatus,
  ReviewStatus,
} from './event.ts'
import type { FalsePositiveType } from './label.ts'

/** 즉시 판정 결과. 결과가 없으면 summary·confidence는 null */
export interface QuickResult {
  status: QuickStatus
  /** 40자 이내 */
  summary: string | null
  confidence: number | null
}

/** 시간 범위 (segments·gaps 항목) */
export interface TimeRange {
  start_at: number
  end_at: number
}

/** 사람별 재생 범위. status는 recording / ready / expired / unavailable (API 설계서 2.4 ClipStatus). 모르는 값도 올 수 있다 */
export interface EventClip {
  start_at: number
  end_at: number
  status: string
  segments: TimeRange[]
  gaps: TimeRange[]
  /** 이벤트 클립 presigned URL. 업로드 전이거나 실패하면 null */
  url: string | null
}

/** 근거 프레임 */
export interface EventSnapshot {
  ts: number
  url: string
  track_id: number
  /** [x1, y1, x2, y2], 영상 크기 대비 0~1 */
  bbox: [number, number, number, number]
}

/** 구간 판정 성공 결과 (배회·쓰러짐) */
export interface ClipAssessmentResult {
  attempt: number
  reason: string
  start_at: number
  end_at: number
  summary: string | null
  description: string | null
  action: string | null
  is_false_positive: boolean
  reasons: unknown
  /** 출동 권고. 결정은 관제 요원이 한다 */
  dispatch_needed: boolean | null
  confidence: number | null
  timeline: unknown
  appearance: unknown
}

/** 구간 판정 상태. 침입·이탈은 clip_assessment 자체가 null */
export interface ClipAssessment {
  status: ClipAssessmentStatus
  attempt: number
  /** 성공 전에는 null */
  last_success: ClipAssessmentResult | null
}

/** 관제 판단. 검토 전에는 status를 뺀 값이 null */
export interface EventReview {
  status: ReviewStatus
  reviewed_by: string | null
  reviewed_at: number | null
}

/** 이벤트가 속한 출동. 배치 전에는 assignee·assigned_at이 null */
export interface EventDispatch {
  dispatch_id: string
  status: DispatchStatus
  /** 같은 출동에 묶인 이벤트 */
  event_ids: string[]
  assignee: string | null
  assigned_at: number | null
  sent_at: number | null
  completed_at: number | null
  appearance_status: string | null
}

/** 관제 라벨 (API 설계서 7.5) */
export interface OperatorLabelInfo {
  label: OperatorLabel
  false_positive_type: FalsePositiveType | null
  memo: string | null
  labeled_by: string | null
  labeled_at: number | null
}

/** E-02 GET /events/{event_id} 응답 */
export interface EventDetail {
  event_id: string
  camera_id: string
  camera_name: string | null
  is_ir: boolean
  track_id: number
  roi_id: string
  type: EventType
  state: EventState
  /** 엔진에 적용된 기준값 */
  rule: unknown
  /** ROI 진입 시각 */
  entered_at: number
  /** 판정 조건 충족 시각 */
  started_at: number
  ended_at: number | null
  end_reason: string | null
  updated_at: number
  priority: Priority
  quick: QuickResult
  /** 인상착의와 출처 단계. 없으면 null */
  appearance: unknown
  clip: EventClip | null
  snapshot: EventSnapshot | null
  clip_assessment: ClipAssessment | null
  suspected_false_positive: boolean
  review: EventReview
  dispatch: EventDispatch | null
  operator_label: OperatorLabelInfo | null
}
