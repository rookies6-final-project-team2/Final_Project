import type { DispatchResponse, RejectResponse, ReviewDecisionRequest } from '../types/dispatch.ts'
import { apiPost } from './client.ts'

/**
 * D-01 POST /dispatches (API 설계서 8장). 고른 이벤트를 한 번에 출동 확정한다
 * 새 확정 201, 같은 목록 재시도 200. 이미 다른 출동에 속한 이벤트가 섞이면 409 ALREADY_DISPATCHED
 */
export function createDispatch(eventIds: string[]) {
  return apiPost<DispatchResponse>('/dispatches', { event_ids: eventIds } satisfies ReviewDecisionRequest)
}

/**
 * D-02 POST /events/reject (API 설계서 8장). 고른 이벤트를 한 번에 출동 안 함으로 처리한다
 * 전부 처리하거나 전부 처리하지 않는다(12/10). 출동 확정된 이벤트가 섞이면 409 ALREADY_REVIEWED
 */
export function rejectEvents(eventIds: string[]) {
  return apiPost<RejectResponse>('/events/reject', { event_ids: eventIds } satisfies ReviewDecisionRequest)
}
