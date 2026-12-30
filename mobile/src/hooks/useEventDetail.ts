import { useQuery } from '@tanstack/react-query'
import { getEvent } from '../api/events'

/** E-02 이벤트 상세 */
export function useEventDetail(eventId: string) {
  return useQuery({ queryKey: ['event', eventId], queryFn: () => getEvent(eventId) })
}
