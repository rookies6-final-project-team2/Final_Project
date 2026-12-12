// E-01 이벤트 목록 타입 (API 설계서 2.4 공통 열거값, 7.1 E-01)
// 서버가 문서에 없는 enum 값을 보내도 화면이 깨지지 않도록 표시 매핑에서 기본값을 둔다 (lib/eventDisplay.ts)

export type EventType = 'intrusion' | 'loitering' | 'leaving' | 'fall'
export type EventState = 'start' | 'update' | 'end'
export type QuickStatus =
  | 'PENDING'
  | 'PERSON'
  | 'NOT_PERSON'
  | 'SKIPPED'
  | 'FAILED'
  | 'TIMEOUT'
export type ClipAssessmentStatus = 'PENDING' | 'DONE' | 'FAILED' | 'TIMEOUT'
export type ReviewStatus = 'WAITING' | 'REJECTED' | 'DISPATCHED'
export type Priority = 'NORMAL' | 'LOW'
export type DispatchStatus = 'PENDING' | 'PROCESSING' | 'SENT' | 'COMPLETED'
export type OperatorLabel = 'PERSON' | 'FALSE_POSITIVE'

// E-01 응답 항목 한 행. 시각은 UTC epoch 밀리초
export interface EventListItem {
  event_id: string
  camera_id: string
  camera_name: string | null
  type: EventType
  roi_id: string
  track_id: number
  state: EventState
  started_at: number
  ended_at: number | null
  updated_at: number
  priority: Priority
  quick_status: QuickStatus
  /** 배회·쓰러짐의 구간 판정 상태. 침입·이탈은 null */
  clip_status: ClipAssessmentStatus | null
  review_status: ReviewStatus
  /** 출동 또는 출동 안 함을 결정한 시각(완료 시각 열). 대기는 null */
  reviewed_at: number | null
  dispatch_id: string | null
  dispatch_status: DispatchStatus | null
  /** 배회·쓰러짐의 출동 권고. 침입·이탈이거나 미판정이면 null */
  dispatch_needed: boolean | null
  /** 관제 라벨. 미입력은 null */
  operator_label: OperatorLabel | null
  summary: string | null
}

export interface EventListResponse {
  items: EventListItem[]
  next_cursor: string | null
  /** include_total=true일 때만 온다 */
  total_count?: number
}

export type EventSort = 'desc' | 'asc' | 'priority'

/** E-01 label 쿼리 값. none은 라벨 미입력 */
export type LabelFilter = OperatorLabel | 'none'

/** E-01 state 쿼리 값. open은 ended_at=null(진행 중), closed는 종료된 이벤트 */
export type EventStateFilter = 'open' | 'closed'

// E-01 쿼리. 배열 값은 같은 키를 반복해 보낸다(OR)
export interface EventListQuery {
  /** started_at 범위 시작 (epoch ms) */
  from?: number
  /** started_at 범위 끝 (epoch ms) */
  to?: number
  camera_id?: string[]
  type?: EventType[]
  state?: EventStateFilter
  review_status?: ReviewStatus[]
  priority?: Priority
  label?: LabelFilter[]
  sort?: EventSort
  size?: number
  cursor?: string
  /** 이 시각 이상으로 변경된 이벤트 (epoch ms). SSE 재연결 후 재동기화에 쓴다 (API 설계서 4장·7.1) */
  updated_since?: number
  include_total?: boolean
}
