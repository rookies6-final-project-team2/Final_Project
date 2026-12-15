// S-01 재연결 후 재동기화 (API 설계서 4장, 화면설계서 3.3 "재연결")
import type { QueryClient } from '@tanstack/react-query'
import { fetchEvents } from '../api/events.ts'

/**
 * 끊긴 시각에서 이만큼 앞부터 다시 조회한다 (브라우저와 서버의 시각 차 여유)
 * TODO(임시 규칙, #85): 값은 문서에 없다
 */
const RESYNC_MARGIN_MS = 5_000
/** updated_since 조회 한 페이지 크기 (E-01 최대 100) */
const RESYNC_PAGE_SIZE = 100
/** 너무 오래 끊겼을 때 끝없이 조회하지 않도록 둔 한도. 넘으면 그 뒤 변경분의 E-02 캐시는 무효화하지 않는다 (목록·C-01은 어차피 모두 다시 불러온다) */
const RESYNC_MAX_PAGES = 5

/**
 * 다시 연결된 뒤 화면을 서버와 맞춘다
 * 1. E-01 updated_since(끊긴 시각 − 여유)로 바뀐 이벤트를 찾아 그 이벤트의 E-02 캐시를 무효화
 * 2. 목록(['events'])과 C-01(['cameras'])을 다시 불러온다. 목록은 그룹·페이지별 서버 조회라
 *    행 단위로 병합하지 않고 다시 불러온다. 1이 실패해도 2는 한다
 * TODO(팀 확인, #85): 버퍼 밖인지는 서버만 알 수 있어 재연결 때마다 한다
 */
export async function resyncAfterReconnect(queryClient: QueryClient, lostAt: number) {
  const changedIds = new Set<string>()
  try {
    let cursor: string | undefined
    for (let page = 0; page < RESYNC_MAX_PAGES; page++) {
      const res = await fetchEvents({
        updated_since: lostAt - RESYNC_MARGIN_MS,
        size: RESYNC_PAGE_SIZE,
        cursor,
      })
      for (const item of res.items) changedIds.add(item.event_id)
      if (res.next_cursor == null) break
      cursor = res.next_cursor
    }
  } catch (error) {
    console.warn('[SSE] 재연결 후 변경분 조회에 실패했습니다. 목록 전체를 다시 불러옵니다.', error)
  }

  await Promise.all([
    ...[...changedIds].map((id) => queryClient.invalidateQueries({ queryKey: ['event', id] })),
    queryClient.invalidateQueries({ queryKey: ['events'] }),
    queryClient.invalidateQueries({ queryKey: ['cameras'] }),
  ])
}
