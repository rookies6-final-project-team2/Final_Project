import { useCallback, useMemo, useState } from 'react'
import { checkedForSelection, neighborId, replacementAt } from '../lib/dashboardSelection.ts'
import type { EventListItem } from '../types/event.ts'
import type { PendingGroupCollapsed } from './usePendingGroupCollapse.ts'
import type { PendingEvents } from './usePendingEvents.ts'

/** 선택 상태 큰 영상 탭 (화면설계서 W-01 #13) */
export type VideoTab = 'live' | 'snapshot' | 'clip'

interface SelectionState {
  /** 사용자가 마지막으로 고른 이벤트(고를 때의 행 값) */
  item: EventListItem | null
  /** 고를 때의 표시 위치. 그 이벤트가 사라지면 이 위치로 대신 고른다 */
  index: number
  checked: ReadonlySet<string>
  /** 썸네일로 고른 확대 카메라. null이면 선택한 이벤트의 카메라 */
  viewCameraId: string | null
  /** 큰 영상 탭. TODO(임시 규칙, #85): 다른 이벤트를 고르면 실시간으로 돌아간다 */
  tab: VideoTab
}

const EMPTY: SelectionState = { item: null, index: 0, checked: new Set(), viewCameraId: null, tab: 'live' }

/**
 * 대시보드 이벤트 선택 상태 (화면설계서 W-01 이벤트 선택 상태, #7·#11·#17)
 * 목록이 바뀌면(판단 완료로 빠짐, 새로고침) 저장한 선택을 그대로 쓰지 않고 지금 목록 기준으로 다시 계산한다.
 * 정렬을 바꿔 다시 불러오는 동안(ready=false)에는 저장한 선택을 그대로 둔다
 */
export function useDashboardSelection(
  { ordered, groups, ready, needCheck, suspected }: PendingEvents,
  collapsed: PendingGroupCollapsed,
) {
  const [state, setState] = useState<SelectionState>(EMPTY)

  // ↑/↓·이전/다음은 펼친 그룹의 카드만 오간다. 접힌 그룹의 이벤트를 선택해 둔 채 접어도 선택은 유지한다
  const navigable = useMemo<EventListItem[]>(
    () => [
      ...(collapsed.needCheck ? [] : needCheck.items),
      ...(collapsed.suspected ? [] : suspected.items),
    ],
    [collapsed.needCheck, collapsed.suspected, needCheck.items, suspected.items],
  )

  const current = useMemo(() => {
    if (state.item == null) return EMPTY
    if (!ready) return state

    const index = ordered.findIndex((e) => e.event_id === state.item?.event_id)
    if (index >= 0) {
      // 체크한 이벤트 중 목록에서 빠진 것은 지운다
      const ids = new Set(ordered.map((e) => e.event_id))
      const checked = new Set([...state.checked].filter((id) => ids.has(id)))
      return { ...state, item: ordered[index], index, checked }
    }

    // 선택한 이벤트가 목록에서 사라짐 → 같은 위치의 다음(없으면 이전) 이벤트를 새로 고른 것처럼 계산
    const next = replacementAt(ordered, state.index)
    if (next == null) return EMPTY
    return {
      item: next,
      index: ordered.indexOf(next),
      checked: checkedForSelection(groups, next.event_id),
      viewCameraId: null,
      tab: 'live',
    } satisfies SelectionState
  }, [state, ordered, groups, ready])

  const selectItem = useCallback(
    (eventId: string) => {
      const index = ordered.findIndex((e) => e.event_id === eventId)
      if (index < 0) return
      setState({
        item: ordered[index],
        index,
        checked: checkedForSelection(groups, eventId),
        viewCameraId: null,
        tab: 'live',
      })
    },
    [ordered, groups],
  )

  const clear = useCallback(() => setState(EMPTY), [])

  /** 카드 클릭. TODO(임시 규칙, #85): 선택한 카드를 다시 누르면 선택 해제 (문서에 해제 방법이 없음) */
  const select = useCallback(
    (eventId: string) => {
      if (current.item?.event_id === eventId) clear()
      else selectItem(eventId)
    },
    [current.item, clear, selectItem],
  )

  /** 체크박스. 선택 전이면 그 이벤트를 선택하고, 선택 후에는 같은 카메라 이벤트만 켜고 끈다 (화면설계서 3.4) */
  const toggleCheck = useCallback(
    (eventId: string) => {
      const selected = current.item
      if (selected == null) {
        selectItem(eventId)
        return
      }
      const target = ordered.find((e) => e.event_id === eventId)
      if (target == null || target.camera_id !== selected.camera_id) return
      const checked = new Set(current.checked)
      if (checked.has(eventId)) checked.delete(eventId)
      else checked.add(eventId)
      setState({ ...current, checked })
    },
    [current, ordered, selectItem],
  )

  /**
   * ↑/↓: 펼친 그룹 안에서 표시 순서로 이전·다음 이벤트. 선택이 없을 때 ↓는 첫 이벤트
   * 선택한 이벤트가 접힌 그룹에 있으면 움직이지 않는다
   */
  const move = useCallback(
    (delta: 1 | -1) => {
      const id = neighborId(navigable, current.item?.event_id ?? null, delta)
      if (id != null) selectItem(id)
    },
    [navigable, current.item, selectItem],
  )

  /**
   * 썸네일 클릭. 확대 카메라만 바꾸고 선택한 이벤트는 그대로 둔다
   * 근거 스냅샷·구간 재생은 선택한 이벤트의 카메라 기준이라, 다른 카메라를 확대하면 실시간 탭으로 바꾼다
   * TODO(임시 규칙, #85): 썸네일·탭 연동은 문서에 없음
   */
  const viewCamera = useCallback(
    (cameraId: string) => {
      if (current.item == null) return
      setState({ ...current, viewCameraId: cameraId, tab: 'live' })
    },
    [current],
  )

  /**
   * 영상 탭 바꾸기. 근거 스냅샷·구간 재생을 고르면 확대 카메라를 이벤트 카메라로 되돌려
   * 썸네일 테두리와 큰 영역의 카메라가 늘 같게 한다 (TODO(임시 규칙, #85))
   */
  const setTab = useCallback(
    (tab: VideoTab) => {
      if (current.item == null) return
      setState({ ...current, tab, viewCameraId: tab === 'live' ? current.viewCameraId : null })
    },
    [current],
  )

  const selected = current.item
  const hasPrev = neighborId(navigable, selected?.event_id ?? null, -1) != null
  const hasNext = neighborId(navigable, selected?.event_id ?? null, 1) != null

  return {
    selected,
    checkedIds: current.checked as ReadonlySet<string>,
    viewCameraId: current.viewCameraId ?? selected?.camera_id ?? null,
    hasPrev,
    hasNext,
    select,
    /** 토글 없이 그 이벤트를 선택한다. 목록에 없으면 아무것도 하지 않는다 (토스트 [보기]) */
    selectEvent: selectItem,
    toggleCheck,
    move,
    clear,
    viewCamera,
    tab: current.tab,
    setTab,
  }
}
