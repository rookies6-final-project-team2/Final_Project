import type { EventListQuery, EventListResponse } from '../types/event.ts'
import type { EventDetail } from '../types/eventDetail.ts'
import type { EventDetections } from '../types/eventDetections.ts'
import { apiGet } from './client.ts'

/**
 * E-04 GET /events/{event_id}/clip (API 설계서 7.4) 주소. video/mp4, Range 요청 지원
 * <video src>로 브라우저가 직접 받으므로 fetch를 쓰지 않고 주소만 만든다
 * segment_start_at을 생략하면 첫 번째 연속 구간을 준다
 */
export function eventClipUrl(eventId: string, segmentStartAt?: number) {
  const base = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'
  const query = segmentStartAt == null ? '' : `?segment_start_at=${segmentStartAt}`
  return `${base}/events/${encodeURIComponent(eventId)}/clip${query}`
}

/** E-02 GET /events/{event_id} (API 설계서 7.2). 없으면 404 EVENT_NOT_FOUND */
export function fetchEventDetail(eventId: string, signal?: AbortSignal) {
  return apiGet<EventDetail>(`/events/${encodeURIComponent(eventId)}`, {}, signal)
}

/**
 * E-03 GET /events/{event_id}/detections (API 설계서 7.3). 이벤트 대상 한 명의 재생 범위 bbox와 검출 공백
 * step(기본 1)은 보내지 않는다
 */
export function fetchEventDetections(eventId: string, signal?: AbortSignal) {
  return apiGet<EventDetections>(`/events/${encodeURIComponent(eventId)}/detections`, {}, signal)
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
      updated_since: query.updated_since,
      include_total: query.include_total,
    },
    signal,
  )
}
