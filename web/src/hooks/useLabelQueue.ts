import { useInfiniteQuery } from '@tanstack/react-query'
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
  /** 지금까지 받은 대기열 (받은 순서대로 이어 붙임) */
  items: EventListItem[]
  /** 처음 받을 때의 전체 미입력 건수(include_total). 서버가 주지 않으면 받은 항목 수 */
  total: number
}

/** 한 번 요청에 받는 건수 (API 설계서 7.1 size 최대 100) */
const PAGE_SIZE = 100
/** 한 묶음에 요청하는 최대 페이지 수. 한 번에 최대 500건 (PR #199 리뷰, 12/18) */
const PAGES_PER_CHUNK = 5

/** 한 묶음(최대 PAGES_PER_CHUNK 페이지)의 결과 */
interface QueueChunk {
  items: EventListItem[]
  /** 첫 묶음의 첫 요청에서만 받는다 */
  total?: number
  /** 다음 묶음을 받을 커서. null이면 더 없음 */
  nextCursor: string | null
}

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

/** cursor부터 최대 PAGES_PER_CHUNK 페이지를 받는다. 다음 페이지가 없으면 거기서 멈춘다 */
async function fetchChunk(
  query: EventListQuery,
  cursor: string | null,
  signal: AbortSignal,
): Promise<QueueChunk> {
  const items: EventListItem[] = []
  const first = cursor == null
  let total: number | undefined
  let next: string | null = cursor
  for (let page = 0; page < PAGES_PER_CHUNK; page++) {
    const res = await fetchEvents(
      { ...query, size: PAGE_SIZE, cursor: next ?? undefined, include_total: first && page === 0 },
      signal,
    )
    items.push(...res.items)
    if (first && page === 0) total = res.total_count
    next = res.next_cursor ?? null
    if (next == null) break
  }
  return { items, total, nextCursor: next }
}

/**
 * W-05 검토 대기열 (화면설계서 W-05 #1~#3)
 * 처음에는 최대 500건(100건 × 5페이지)만 받고, 남은 이벤트는 [더 불러오기]로 다음 500건씩 이어 받는다(next_cursor 유지)
 * 이벤트가 하루 약 1,000건씩 쌓여(가상 카메라 반복 송출) 끝까지 받으면 요청·행 수가 계속 늘어나기 때문이다(PR #199 리뷰, 12/18)
 * 필터를 정한 시점의 목록을 고정해 쓴다. 저장하면 서버에서는 label=none에서 빠지지만 화면 목록은 그대로 두고 행 상태만 바꾼다
 * - 이어 받는 커서는 정렬값과 식별자 기준이라(API 설계서 7.1) 그 사이 저장한 항목 때문에 다음 묶음이 밀리지 않는다
 * - 키를 ['events', ...]와 나눠 저장·S-01 event.updated로 ['events']가 무효화돼도 순서가 바뀌지 않게 한다
 * - 화면을 떠나면 캐시를 지워(gcTime 0) 다시 들어올 때 새로 받는다
 * - 4xx는 재시도하지 않고 5xx·네트워크 오류는 2번까지 (useEventDetail과 같은 기준)
 */
export function useLabelQueue(filters: LabelQueueFilters) {
  const query = labelQueueQuery(filters)
  const result = useInfiniteQuery({
    queryKey: ['label-queue', query],
    queryFn: ({ pageParam, signal }) => fetchChunk(query, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.nextCursor ?? undefined,
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry: (failureCount, error) =>
      !(error instanceof ApiError && error.status < 500) && failureCount < 2,
  })

  const chunks = result.data?.pages
  let data: LabelQueue | undefined
  if (chunks != null) {
    // 묶음 사이에 같은 이벤트가 다시 오면(서버 커서 기준이 바뀐 경우 등) 처음 것만 둔다
    const seen = new Set<string>()
    const items = chunks
      .flatMap((c) => c.items)
      .filter((item) => (seen.has(item.event_id) ? false : (seen.add(item.event_id), true)))
    data = { items, total: Math.max(chunks[0]?.total ?? 0, items.length) }
  }

  return {
    data,
    isPending: result.isPending,
    /** 첫 묶음을 받지 못함 */
    isError: result.isError && data == null,
    refetch: result.refetch,
    /** 서버에 남은 이벤트가 있음 */
    hasMore: result.hasNextPage,
    loadMore: () => void result.fetchNextPage(),
    loadingMore: result.isFetchingNextPage,
    /** 마지막 [더 불러오기]가 실패함 (받은 목록은 그대로) */
    loadMoreFailed: result.isFetchNextPageError,
  }
}
