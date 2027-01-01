import { useState } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router'
import { useCameras } from '../hooks/useCameras.ts'
import { useEventStream } from '../hooks/useEventStream.ts'
import { useSessionRenewal } from '../hooks/useSessionRenewal.ts'
import type { EventCreatedEventData } from '../types/stream.ts'
import AppHeader from './AppHeader.tsx'
import NewEventToasts from './NewEventToasts.tsx'

/**
 * 한 번에 보이는 토스트 수. 넘치면 오래된 것부터 지운다
 * TODO(임시 규칙, #85): 최대 개수·쌓이는 방향(새 것이 위)은 문서에 없다
 */
const MAX_TOASTS = 3

// 공통 레이아웃: 창 폭 최소 1280px, 그 이상은 화면 폭에 맞춰 늘어남 (1440 고정 폭 아님)
// 1280px 창에서 세로 스크롤바(15~17px)가 생겨도 가로 스크롤이 나오지 않게 최소 폭은 1260px로 둔다
// 대시보드는 영상을 크게 보이려고 본문 여백을 16px로 줄인다 (다른 화면은 24px)
// TODO(팀 확인, #85): 대시보드 여백 16px는 Figma(24px)와 다름
// S-01 SSE는 여기서 하나만 연다. 화면을 옮겨도 연결이 이어진다
function AppLayout() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const isDashboard = pathname === '/'
  const mainPadding = isDashboard ? 'p-4' : 'px-6 py-6'

  // 대시보드는 지켜보기만 해도 사용 중으로 본다
  useSessionRenewal(isDashboard)

  const cameras = useCameras()
  const [toasts, setToasts] = useState<EventCreatedEventData[]>([])

  // 대시보드에 들어오면 토스트를 모두 닫는다(목록이 바로 갱신되므로). 렌더 중에 이전 경로와 비교해 맞춘다
  // TODO(임시 규칙, #85): 문서에 없음
  const [prevPathname, setPrevPathname] = useState(pathname)
  if (prevPathname !== pathname) {
    setPrevPathname(pathname)
    if (isDashboard) setToasts([])
  }

  const streamState = useEventStream({
    // 대시보드에서는 토스트를 띄우지 않는다 (화면설계서 3.2, 12/09 결정). 같은 event_id는 한 번만
    onCreated: (data) => {
      if (isDashboard) return
      setToasts((prev) =>
        prev.some((t) => t.event_id === data.event_id)
          ? prev
          : [data, ...prev].slice(0, MAX_TOASTS),
      )
    },
  })

  // event.created에는 camera_name이 없어 C-01에서 찾는다. 없으면 camera_id
  const cameraName = (cameraId: string) =>
    cameras.data?.items.find((c) => c.camera_id === cameraId)?.name ?? cameraId

  const closeToast = (eventId: string) =>
    setToasts((prev) => prev.filter((t) => t.event_id !== eventId))

  // [보기]: 대시보드에서 그 이벤트를 선택한다. 이미 처리됐으면 상세로 간다 (useRequestedEvent가 ?event=를 읽음)
  const viewToast = (eventId: string) => {
    closeToast(eventId)
    navigate(`/?event=${encodeURIComponent(eventId)}`)
  }

  return (
    <div className="min-h-screen min-w-[1260px] bg-night">
      <AppHeader streamLost={streamState === 'lost'} />
      <main className={mainPadding}>
        <Outlet />
      </main>
      {!isDashboard && (
        <NewEventToasts
          toasts={toasts}
          cameraName={cameraName}
          onView={viewToast}
          onClose={closeToast}
        />
      )}
    </div>
  )
}

export default AppLayout
