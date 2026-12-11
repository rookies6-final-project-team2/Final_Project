import { useInfiniteQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import { fetchEvents } from '../api/events.ts'
import type { EventListItem, EventListQuery } from '../types/event.ts'

/** 목록 한 페이지 크기 (화면설계서 W-02 #14, E-01 기본 20) */
export const PAGE_SIZE = 20

/**
 * E-01 무한 스크롤 조회 (화면설계서 W-02 #14). 다음 페이지는 같은 쿼리에 next_cursor만 더한다 (API 설계서 2.3)
 * total은 첫 페이지의 total_count(include_total=true). 없으면 undefined
 */
export function useInfiniteEventList(
  query: Omit<EventListQuery, 'cursor' | 'size' | 'include_total'>,
  enabled = true,
) {
  const result = useInfiniteQuery({
    queryKey: ['events', 'infinite', query],
    queryFn: ({ pageParam, signal }) =>
      fetchEvents(
        { ...query, size: PAGE_SIZE, include_total: true, cursor: pageParam },
        signal,
      ),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
    enabled,
  })

  const pages = result.data?.pages
  const items = useMemo<EventListItem[]>(
    () => pages?.flatMap((p) => p.items) ?? [],
    [pages],
  )
  const total = pages?.[0]?.total_count

  return { ...result, items, total }
}

export type InfiniteEventList = ReturnType<typeof useInfiniteEventList>
