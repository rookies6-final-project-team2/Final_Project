import type { LabelPutRequest, LabelPutResponse } from '../types/label.ts'
import { apiPut } from './client.ts'

/**
 * L-01 PUT /events/{event_id}/label (API 설계서 7.5). 같은 이벤트에 다시 보내면 덮어쓴다
 * 오류: 400 INVALID_PARAMETER(label 값 오류, 오탐인데 종류 없음), 403 FORBIDDEN, 404 EVENT_NOT_FOUND
 */
export function putEventLabel(eventId: string, body: LabelPutRequest) {
  return apiPut<LabelPutResponse>(`/events/${encodeURIComponent(eventId)}/label`, body)
}
