import { useQuery } from '@tanstack/react-query'
import { ApiError } from '../api/client.ts'
import { fetchEvents } from '../api/events.ts'
import type { ListSort } from '../lib/eventListParams.ts'
import type { EventListItem, EventListQuery, EventType } from '../types/event.ts'

/** 대기열 필터 (화면설계서 W-05 #2). 대상(라벨 미입력)은 고정이라 받지 않는다 */
export interface LabelQueueFilters {
  /** started_at 범위 (epoch ms). 없으면 제한 없음 */
  from?: number
  to?: number
  /** 카메라 단일 선택. 없으면 전체 */
  cameraId?: string
  /** 종류 다중 선택 (type 반복 = OR). 없으면 전체 */
  types?: EventType[]
  /** started_at 정렬. 없으면 과거순(asc, 화면설계서 W-05 #2 기본값) */
  sort?: ListSort
}

export interface LabelQueue {
  items: EventListItem[]
  /** 받은 시점의 전체 건수(include_total). 서버가 주지 않으면 받은 항목 수 */
  total: number
}

/** 한 번에 받는 최대 건수 (API 설계서 7.1 size 최대 100) */
const PAGE_SIZE = 100

/**
 * E-01 조회 쿼리. 1차는 review_status 조건 없이 라벨 없는 이벤트 전체 (API 설계서 7.5, 화면설계서 W-05 #2, 12/17 결정)
 * TODO(백엔드 확인, #193): D-01·D-02 구현 뒤 review_status=REJECTED&review_status=DISPATCHED를 더할지 재검토
 */
export function labelQueueQuery(filters: LabelQueueFilters): EventListQuery {
  return {
    from: filters.from,
    to: filters.to,
    camera_id: filters.cameraId != null ? [filters.cameraId] : undefined,
    type: filters.types,
    label: ['none'],
    sort: filters.sort ?? 'asc',
  }
}

/** 다음 페이지가 없을 때까지 모두 받아 한 목록으로 만든다 */
async function fetchAllPages(query: EventListQuery, signal: AbortSignal): Promise<LabelQueue> {
  const items: EventListItem[] = []
  let total: number | undefined
  let cursor: string | undefined
  do {
    const page = await fetchEvents(
      { ...query, size: PAGE_SIZE, cursor, include_total: cursor == null },
      signal,
    )
    items.push(...page.items)
    if (cursor == null) total = page.total_count
    cursor = page.next_cursor ?? undefined
  } while (cursor != null)
  return { items, total: total ?? items.length }
}

/**
 * W-05 검토 대기열 (화면설계서 W-05 #1~#3)
 * 필터를 정한 시점의 목록을 고정해 쓴다. 저장하면 서버에서는 label=none에서 빠지지만 화면 목록은 그대로 두고 행 상태만 바꾼다
 * - 키를 ['events', ...]와 나눠 저장·S-01 event.updated로 ['events']가 무효화돼도 순서가 바뀌지 않게 한다
 * - 화면을 떠나면 캐시를 지워(gcTime 0) 다시 들어올 때 새로 받는다
 * - 4xx는 재시도하지 않고 5xx·네트워크 오류는 2번까지 (useEventDetail과 같은 기준)
 */
export function useLabelQueue(filters: LabelQueueFilters) {
  const query = labelQueueQuery(filters)
  return useQuery({
    queryKey: ['label-queue', query],
    queryFn: ({ signal }) => fetchAllPages(query, signal),
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry: (failureCount, error) =>
      !(error instanceof ApiError && error.status < 500) && failureCount < 2,
  })
}
