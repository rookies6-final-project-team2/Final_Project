import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import CameraFocusView from '../components/dashboard/CameraFocusView.tsx'
import CameraGrid from '../components/dashboard/CameraGrid.tsx'
import CameraThumbnailRow from '../components/dashboard/CameraThumbnailRow.tsx'
import PendingEventPanel from '../components/dashboard/PendingEventPanel.tsx'
import SelectedEventView from '../components/dashboard/SelectedEventView.tsx'
import { useCameras } from '../hooks/useCameras.ts'
import { useDashboardSelection } from '../hooks/useDashboardSelection.ts'
import { usePendingGroupCollapse } from '../hooks/usePendingGroupCollapse.ts'
import { useLiveDetectionsStream } from '../hooks/useLiveDetections.ts'
import { usePendingEvents } from '../hooks/usePendingEvents.ts'
import type { ListSort } from '../lib/eventListParams.ts'

/** 입력칸·선택 상자에 포커스가 있으면 방향키·Esc를 그 요소에 맡긴다 */
function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  return (
    target.isContentEditable ||
    target instanceof HTMLInputElement ||
    target instanceof HTMLTextAreaElement ||
    target instanceof HTMLSelectElement
  )
}

// W-01 대시보드 (화면설계서 W-01). 왼쪽 실시간 영상, 오른쪽 처리할 이벤트
// 이벤트를 고르면 왼쪽이 선택한 이벤트의 확대 영역으로 바뀌고, 카메라는 아래 썸네일 줄로 내려간다
// 선택 없음에서 카메라 타일을 누르면 그 카메라를 크게 보기(CameraFocusView). URL에는 남기지 않는다(이벤트 선택과 같이 새로고침하면 2×2)
// TODO(임시 규칙, #185): 카메라 크게 보기와 그 규칙은 화면설계서 W-01에 없다
//  - 닫기: [닫기]·Esc → 2×2, 돌아오면 그 타일에 초점. 크게 보이는 카메라의 썸네일을 다시 누르면 그대로
//  - 크게 보기 중 이벤트를 고르면(카드·체크박스·↑/↓·토스트 [보기]) 이벤트 선택 상태. 그 뒤 선택을 해제하면 2×2로 돌아간다
//  - 크게 보던 카메라가 C-01 목록에서 빠지면 2×2
// 화면 높이에 맞춘다: 헤더 60px + 본문 위아래 여백 32px(대시보드는 16px씩)을 뺀 높이
// 1280×720에서도 페이지가 스크롤되지 않게 최소 높이는 560px. 폭은 최소 1280px부터 늘어난다
function DashboardPage() {
  const [sort, setSort] = useState<ListSort>('desc')
  const pending = usePendingEvents(sort)
  const groupCollapse = usePendingGroupCollapse()
  const selection = useDashboardSelection(pending, groupCollapse.collapsed)
  const cameras = useCameras()
  const cameraItems = cameras.data?.items ?? []
  // S-02 실시간 검출: 대시보드당 연결 하나, C-01 카메라를 camera_id 반복 쿼리로 (API 설계서 4.1)
  // 페이지를 떠나면 연결을 닫고 박스를 지운다
  useLiveDetectionsStream(cameraItems.map((c) => c.camera_id))

  const { selected, move, clear } = selection

  // 카메라 크게 보기. 이벤트 선택이 우선이고, 이벤트를 고르면 지운다
  const [focusCameraId, setFocusCameraId] = useState<string | null>(null)
  // 크게 보기에서 2×2로 돌아올 때 초점을 되돌릴 카메라 (2×2를 그릴 때 한 번 읽음)
  const [returnFocusCameraId, setReturnFocusCameraId] = useState<string | null>(null)
  const focusCamera =
    selected == null ? (cameraItems.find((c) => c.camera_id === focusCameraId) ?? null) : null
  const openCamera = useCallback((cameraId: string) => setFocusCameraId(cameraId), [])
  const closeCamera = useCallback(() => {
    setReturnFocusCameraId(focusCameraId)
    setFocusCameraId(null)
  }, [focusCameraId])
  // 이벤트를 고르면(카드·체크박스·↑/↓·토스트 [보기] 모두) 크게 보기를 지운다. 선택을 해제하면 2×2로 돌아간다
  // 렌더 중 이전 값과 비교해 바로 고친다(effect로 한 번 더 그리지 않게)
  const selectedId = selected?.event_id ?? null
  const [prevSelectedId, setPrevSelectedId] = useState(selectedId)
  if (selectedId !== prevSelectedId) {
    setPrevSelectedId(selectedId)
    if (selectedId != null && focusCameraId != null) {
      setFocusCameraId(null)
      setReturnFocusCameraId(null)
    }
  }

  // ↑/↓ 이전·다음 이벤트, Esc 선택 해제 (화면설계서 W-01 #11). 카메라 크게 보기 중이면 Esc로 닫는다
  // 정렬 드롭다운처럼 방향키를 직접 처리한 요소가 있으면(defaultPrevented) 넘긴다
  // TODO(임시 규칙, #85): Esc로 선택 해제는 문서에 없음
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || isTypingTarget(e.target)) return
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault()
        move(e.key === 'ArrowDown' ? 1 : -1)
      } else if (e.key === 'Escape' && selected != null) {
        clear()
      } else if (e.key === 'Escape' && focusCamera != null) {
        closeCamera()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [move, clear, selected, focusCamera, closeCamera])

  // 신규 이벤트 토스트 [보기]로 온 경우(/?event=<id>): 처리할 이벤트 조회가 끝나면 그 이벤트를 선택하고 쿼리를 지운다
  // 목록에 없으면(다른 관제 요원이 이미 처리함 등) 그 이벤트의 상세로 보낸다. [뒤로]를 누르면 알림을 본 화면으로 돌아간다
  // 목록 조회가 실패했으면 처리 여부를 알 수 없으므로 대시보드에 머문다
  // TODO(임시 규칙, #263): 화면설계서에는 "W-01에서 해당 이벤트 선택"만 있다
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const requestedEventId = searchParams.get('event')
  const { selectEvent } = selection
  const listSettled =
    pending.ready && !pending.needCheck.isFetching && !pending.suspected.isFetching
  const listFailed = pending.needCheck.isError || pending.suspected.isError
  const requestedInList = pending.ordered.some((e) => e.event_id === requestedEventId)
  useEffect(() => {
    if (requestedEventId == null || !listSettled) return
    if (!requestedInList && !listFailed) {
      navigate(`/events/${encodeURIComponent(requestedEventId)}`, { replace: true })
      return
    }
    selectEvent(requestedEventId)
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        next.delete('event')
        return next
      },
      { replace: true },
    )
  }, [requestedEventId, listSettled, listFailed, requestedInList, navigate, selectEvent, setSearchParams])

  const viewCamera = cameraItems.find((c) => c.camera_id === selection.viewCameraId) ?? null
  // [출동]·[출동 안 함] 대상: 체크한 이벤트를 표시 순서대로
  const { checkedIds } = selection
  const checkedEvents = useMemo(
    () => pending.ordered.filter((e) => checkedIds.has(e.event_id)),
    [pending.ordered, checkedIds],
  )

  return (
    <div className="flex h-[calc(100dvh-92px)] min-h-[560px] gap-4">
      <h1 className="sr-only">대시보드</h1>

      {selected == null && focusCamera == null ? (
        <CameraGrid onOpenCamera={openCamera} returnFocusCameraId={returnFocusCameraId} />
      ) : focusCamera != null ? (
        // 이벤트 선택 상태와 같은 크기 기준 상자와 썸네일 줄
        <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-4 [container-type:size]">
          <CameraFocusView camera={focusCamera} onClose={closeCamera} />
          <CameraThumbnailRow
            cameras={cameraItems}
            activeCameraId={focusCamera.camera_id}
            onSelectCamera={openCamera}
          />
        </div>
      ) : selected == null ? null : (
        // 크기 기준 상자: 썸네일 줄이 이 상자의 폭·높이(cqw·cqh)로 큰 영상 크기를 미리 계산한다
        <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-4 [container-type:size]">
          <SelectedEventView
            event={selected}
            viewCamera={viewCamera}
            checkedEvents={checkedEvents}
            hasPrev={selection.hasPrev}
            hasNext={selection.hasNext}
            onMove={move}
            tab={selection.tab}
            onTabChange={selection.setTab}
          />
          <CameraThumbnailRow
            cameras={cameraItems}
            activeCameraId={selection.viewCameraId}
            onSelectCamera={selection.viewCamera}
          />
        </div>
      )}

      <PendingEventPanel
        pending={pending}
        sort={sort}
        onSortChange={setSort}
        collapsed={groupCollapse.collapsed}
        onToggleCollapsed={groupCollapse.toggle}
        selectedId={selected?.event_id ?? null}
        selectedCameraId={selected?.camera_id ?? null}
        checkedIds={selection.checkedIds}
        onSelect={selection.select}
        onToggleCheck={selection.toggleCheck}
      />
    </div>
  )
}

export default DashboardPage
