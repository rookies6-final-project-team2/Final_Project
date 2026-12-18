import { useQuery } from '@tanstack/react-query'
import { fetchEvents } from '../api/events.ts'
import type { EventListQuery } from '../types/event.ts'

/** E-01 목록 조회. 쿼리가 같으면 캐시를 함께 쓴다 */
export function useEventList(query: EventListQuery, enabled = true) {
  return useQuery({
    queryKey: ['events', query],
    queryFn: ({ signal }) => fetchEvents(query, signal),
    enabled,
  })
}
