import { useQuery } from '@tanstack/react-query'
import { ApiError } from '../api/client.ts'
import { fetchEventDetail } from '../api/events.ts'

/**
 * E-02 이벤트 상세. eventId가 null이면 조회하지 않는다
 * S-01 event.updated를 받으면 이 캐시(['event', eventId])를 무효화해 다시 불러온다
 * 404(EVENT_NOT_FOUND)는 다시 시도해도 같으므로 바로 오류로 둔다
 */
export function useEventDetail(eventId: string | null) {
  return useQuery({
    queryKey: ['event', eventId],
    queryFn: ({ signal }) => fetchEventDetail(eventId as string, signal),
    enabled: eventId != null,
    retry: (failureCount, error) =>
      !(error instanceof ApiError && error.status === 404) && failureCount < 2,
  })
}
