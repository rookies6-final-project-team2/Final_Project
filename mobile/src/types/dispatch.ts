// 출동 타입 (API 설계서 2.4, 8장 D-03). 시각은 UTC epoch 밀리초
// 문서에 없는 값이 올 수 있어 화면에서는 상태·종류 표시에 기본값을 둔다

export type EventType = 'intrusion' | 'loitering' | 'leaving' | 'fall'

export type AppearanceStatus = 'PENDING' | 'DONE' | 'FAILED' | 'TIMEOUT'

/** 출동에 묶인 이벤트 1건 */
export interface DispatchEvent {
  event_id: string
  type: EventType
  started_at: number
  /** TODO(인상착의 형식, #286): 문장인지 항목별 값인지 미정(API 설계서 12장). 문장으로 가정한다 */
  appearance: string | null
}

/** D-03은 발송된 출동만 돌려준다 */
export type DispatchListStatus = 'SENT' | 'COMPLETED'

export interface Dispatch {
  dispatch_id: string
  status: DispatchListStatus
  camera_name: string
  site: string
  /** VLM 판정 전에 출동하면 null */
  summary: string | null
  sent_at: number
  completed_at: number | null
  /** 인상착의를 요청할 이벤트가 없으면 null */
  appearance_status: AppearanceStatus | null
  events: DispatchEvent[]
}

/** D-03 GET /dispatches 응답. 발송 최신순 */
export interface DispatchPage {
  items: Dispatch[]
  /** null이면 마지막 페이지 */
  next_cursor: string | null
}
