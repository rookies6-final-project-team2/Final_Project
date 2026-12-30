import { useInfiniteQuery } from '@tanstack/react-query'
import { getDispatches } from '../api/dispatches'
import type { Dispatch, DispatchListStatus } from '../types/dispatch'

const PAGE_SIZE = 20

/** D-03 출동 목록을 이어서 불러온다. 진행 중은 SENT, 처리 완료는 COMPLETED */
export function useDispatches(status: DispatchListStatus, { enabled = true } = {}) {
  return useInfiniteQuery({
    queryKey: ['dispatches', status],
    queryFn: ({ pageParam }) => getDispatches({ status, cursor: pageParam, size: PAGE_SIZE }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
    select: (data) => data.pages.flatMap((page) => page.items),
    enabled,
  })
}

/**
 * 이 이벤트가 묶인 출동을 내 출동 화면이 불러온 목록에서 찾는다. 새로 조회하지는 않는다
 * 장소와 같은 출동의 다른 이벤트는 E-02에 없고 D-03에만 있다
 */
export function useLoadedDispatch(eventId: string): Dispatch | undefined {
  const active = useDispatches('SENT', { enabled: false })
  const completed = useDispatches('COMPLETED', { enabled: false })
  return [...(active.data ?? []), ...(completed.data ?? [])].find(({ events }) =>
    events.some(({ event_id }) => event_id === eventId),
  )
}
