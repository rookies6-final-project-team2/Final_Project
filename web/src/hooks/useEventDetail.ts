import { queryOptions, useQuery } from '@tanstack/react-query'
import { ApiError } from '../api/client.ts'
import { fetchEventDetail } from '../api/events.ts'

/**
 * E-02 이벤트 상세. eventId가 null이면 조회하지 않는다
 * S-01 event.updated를 받으면 이 캐시(['event', eventId])를 무효화해 다시 불러온다
 * 4xx(404 EVENT_NOT_FOUND, 400 INVALID_PARAMETER 등)는 다시 시도해도 같으므로 바로 오류로 둔다
 */
export function useEventDetail(eventId: string | null) {
  return useQuery({ ...eventDetailQuery(eventId ?? ''), enabled: eventId != null })
}

/** E-02 조회 설정. W-03 출동 정보의 묶인 이벤트처럼 여러 건을 함께 조회할 때(useQueries)도 같은 캐시를 쓴다 */
export function eventDetailQuery(eventId: string) {
  return queryOptions({
    queryKey: ['event', eventId],
    queryFn: ({ signal }) => fetchEventDetail(eventId, signal),
    retry: (failureCount, error) =>
      !(error instanceof ApiError && error.status < 500) && failureCount < 2,
  })
}
