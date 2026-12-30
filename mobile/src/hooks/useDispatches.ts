import { useInfiniteQuery } from '@tanstack/react-query'
import { getDispatches } from '../api/dispatches'
import type { DispatchListStatus } from '../types/dispatch'

const PAGE_SIZE = 20

/** D-03 출동 목록을 이어서 불러온다. 진행 중은 SENT, 처리 완료는 COMPLETED */
export function useDispatches(status: DispatchListStatus) {
  return useInfiniteQuery({
    queryKey: ['dispatches', status],
    queryFn: ({ pageParam }) => getDispatches({ status, cursor: pageParam, size: PAGE_SIZE }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
    select: (data) => data.pages.flatMap((page) => page.items),
  })
}
