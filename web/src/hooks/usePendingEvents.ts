import { useMemo } from 'react'
import type { ListSort } from '../lib/eventListParams.ts'
import type { EventListItem } from '../types/event.ts'
import { useInfiniteEventList } from './useInfiniteEventList.ts'

/**
 * 대시보드 처리할 이벤트 (화면설계서 W-01 #5·#6, 3.4)
 * 판단 대기(WAITING)를 그룹마다 priority + sort로 나눠 조회하고, 표시 순서(확인 필요 → 오탐 의심)로 이어 붙인 목록도 준다
 * 이어 붙인 목록은 ↑/↓ 이동과 "선택한 이벤트가 사라지면 다음 이벤트" 처리에 쓴다
 */
export function usePendingEvents(sort: ListSort) {
  const needCheck = useInfiniteEventList({ review_status: ['WAITING'], priority: 'NORMAL', sort })
  const suspected = useInfiniteEventList({ review_status: ['WAITING'], priority: 'LOW', sort })

  const ordered = useMemo<EventListItem[]>(
    () => [...needCheck.items, ...suspected.items],
    [needCheck.items, suspected.items],
  )
  const groups = useMemo(
    () => [needCheck.items, suspected.items],
    [needCheck.items, suspected.items],
  )
  /** 두 그룹 모두 첫 조회가 끝났는지. 정렬을 바꿔 다시 불러오는 동안에는 false */
  const ready = !needCheck.isPending && !suspected.isPending

  return { needCheck, suspected, ordered, groups, ready }
}

export type PendingEvents = ReturnType<typeof usePendingEvents>
