import { Outlet } from 'react-router'
import AppHeader from './AppHeader.tsx'

// 공통 레이아웃: 최소 1280px, 그 이상은 화면 폭에 맞춰 늘어남 (1440 고정 폭 아님)
function AppLayout() {
  return (
    <div className="min-h-screen min-w-[1280px] bg-night">
      <AppHeader />
      <main className="px-6 py-6">
        <Outlet />
      </main>
    </div>
  )
}

export default AppLayout
