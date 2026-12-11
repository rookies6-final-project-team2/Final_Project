import type { EventListQuery, EventListResponse } from '../types/event.ts'
import { apiGet } from './client.ts'

/** E-01 GET /events (API 설계서 7.1). 배열 값은 같은 키를 반복한다 */
export function fetchEvents(query: EventListQuery, signal?: AbortSignal) {
  return apiGet<EventListResponse>(
    '/events',
    {
      from: query.from,
      to: query.to,
      camera_id: query.camera_id,
      type: query.type,
      state: query.state,
      review_status: query.review_status,
      priority: query.priority,
      label: query.label,
      sort: query.sort,
      size: query.size,
      cursor: query.cursor,
      include_total: query.include_total,
    },
    signal,
  )
}
