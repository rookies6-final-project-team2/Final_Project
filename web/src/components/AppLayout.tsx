import { Outlet, useLocation } from 'react-router'
import AppHeader from './AppHeader.tsx'

// 공통 레이아웃: 최소 1280px, 그 이상은 화면 폭에 맞춰 늘어남 (1440 고정 폭 아님)
// 대시보드는 영상을 크게 보이려고 본문 여백을 16px로 줄인다 (다른 화면은 24px)
// TODO(팀 확인, #85): 대시보드 여백 16px는 Figma(24px)와 다름
function AppLayout() {
  const { pathname } = useLocation()
  const mainPadding = pathname === '/' ? 'p-4' : 'px-6 py-6'

  return (
    <div className="min-h-screen min-w-[1280px] bg-night">
      <AppHeader />
      <main className={mainPadding}>
        <Outlet />
      </main>
    </div>
  )
}

export default AppLayout
