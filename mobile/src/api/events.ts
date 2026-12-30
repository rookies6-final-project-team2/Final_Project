import type { EventDetail } from '../types/event'
import { request } from './client'

/** E-02 이벤트 상세 */
export function getEvent(eventId: string): Promise<EventDetail> {
  return request({ method: 'GET', path: `/events/${encodeURIComponent(eventId)}` })
}
