// D-01·D-02 출동 API 타입 (API 설계서 8장)
import type { DispatchStatus } from './event.ts'

/** D-01·D-02 요청 본문. event_ids는 1개 이상 */
export interface ReviewDecisionRequest {
  event_ids: string[]
}

/** D-01 POST /dispatches 응답 (새 확정 201, 같은 목록 재시도 200) */
export interface DispatchResponse {
  dispatch_id: string
  event_ids: string[]
  status: DispatchStatus
  reviewed_by: string | null
  reviewed_at: number | null
  /** 대기자가 없으면 null */
  assignee: string | null
  assigned_at: number | null
  sent_at: number | null
  completed_at: number | null
  appearance_status: string | null
}

/** D-02 POST /events/reject 응답 항목 */
export interface RejectedEvent {
  event_id: string
  review_status: 'REJECTED'
  reviewed_by: string | null
  reviewed_at: number | null
}

/** D-02 POST /events/reject 응답 (전부 처리 또는 전부 미처리) */
export interface RejectResponse {
  items: RejectedEvent[]
}
