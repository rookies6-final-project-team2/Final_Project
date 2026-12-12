import type { EventListQuery, EventListResponse } from '../types/event.ts'
import type { EventDetail } from '../types/eventDetail.ts'
import { apiGet } from './client.ts'

/** E-02 GET /events/{event_id} (API 설계서 7.2). 없으면 404 EVENT_NOT_FOUND */
export function fetchEventDetail(eventId: string, signal?: AbortSignal) {
  return apiGet<EventDetail>(`/events/${encodeURIComponent(eventId)}`, {}, signal)
}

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
