import { useState } from 'react'
import { NavLink, useLocation } from 'react-router'
import { useCameras } from '../hooks/useCameras.ts'
import { useLogout } from '../hooks/useLogout.ts'
import { useMe } from '../hooks/useMe.ts'
import { runAfterLeaveCheck } from '../lib/leaveGuard.ts'
import BrandLogo from './BrandLogo.tsx'

const menuBase = 'flex h-full items-center border-b-2 text-sm font-bold'
const menuActive = 'border-ivory text-ivory'
const menuInactive = 'border-transparent text-mute hover:text-ivory'

/** TODO(임시 문구, #266): 로그아웃 실패 안내는 화면설계서에 없다 */
const LOGOUT_FAILED_MESSAGE = '로그아웃하지 못했습니다. 다시 시도하십시오.'

interface AppHeaderProps {
  /** S-01 SSE가 끊겨 재연결 중이면 true (화면설계서 6장 "SSE 끊김") */
  streamLost?: boolean
}

// 공통 헤더 (화면설계서 3.1): 높이 60, 로고, 메뉴 4개(현재 메뉴 밑줄), 사용자·로그아웃
// SSE가 끊기면 사용자 이름 왼쪽에 "실시간 연결 끊김 · 재연결 중"을 보이고, 다시 연결되면 지운다
function AppHeader({ streamLost = false }: AppHeaderProps) {
  const { pathname, key: locationKey } = useLocation()
  const userName = useMe().data?.name
  const logout = useLogout()
  // 로그아웃에 실패한 화면. 다른 화면으로 옮기면 안내를 지운다
  const [logoutFailedAt, setLogoutFailedAt] = useState<string | null>(null)

  const onLogout = () =>
    // ROI 설정에 저장 안 한 변경이 있으면 먼저 확인한다
    runAfterLeaveCheck(() => {
      setLogoutFailedAt(null)
      logout.mutate(undefined, { onError: () => setLogoutFailedAt(locationKey) })
    })

  // [ROI 설정]은 C-01 첫 카메라의 W-04로 간다. 목록을 받기 전이면 /roi가 받은 뒤 옮겨 준다
  const firstCamera = useCameras().data?.items[0]
  const roiPath = firstCamera == null ? '/roi' : `/roi/${encodeURIComponent(firstCamera.camera_id)}`
  const isRoiActive = pathname === '/roi' || pathname.startsWith('/roi/')

  return (
    <header className="flex h-15 items-center gap-10 border-b border-line bg-panel px-6">
      <BrandLogo />

      <nav className="flex h-full gap-8">
        <NavLink
          to="/"
          end
          className={({ isActive }) =>
            `${menuBase} ${isActive ? menuActive : menuInactive}`
          }
        >
          대시보드
        </NavLink>
        <NavLink
          to="/events"
          className={({ isActive }) =>
            `${menuBase} ${isActive ? menuActive : menuInactive}`
          }
        >
          이벤트
        </NavLink>
        <NavLink
          to="/labels/review"
          className={({ isActive }) =>
            `${menuBase} ${isActive ? menuActive : menuInactive}`
          }
        >
          라벨 검토
        </NavLink>
        {/* 밑줄은 어느 카메라의 ROI 설정이든 표시 */}
        <NavLink
          to={roiPath}
          className={`${menuBase} ${isRoiActive ? menuActive : menuInactive}`}
        >
          ROI 설정
        </NavLink>
      </nav>

      <div className="ml-auto flex items-center gap-4">
        <span role="status" aria-live="polite">
          {streamLost && (
            <span className="flex items-center gap-2 rounded-full border border-amber/60 bg-amber/10 px-3 py-1 text-[13px] font-bold text-amber">
              <span aria-hidden className="size-2 rounded-full bg-amber" />
              실시간 연결 끊김 · 재연결 중
            </span>
          )}
        </span>
        {/* 관제 웹은 관제 요원만 들어올 수 있어(RequireAuth) 역할은 늘 같다 */}
        <span className="flex text-sm">
          <span title={userName} className="max-w-40 truncate font-bold text-ivory">
            {userName}
          </span>
          <span className="whitespace-pre text-mute"> · 관제 요원</span>
        </span>
        <span role="alert" className="text-xs text-type-alert empty:hidden">
          {logoutFailedAt === locationKey && LOGOUT_FAILED_MESSAGE}
        </span>
        <button
          type="button"
          onClick={onLogout}
          disabled={logout.isPending}
          className="h-8 rounded-full border border-line2 px-4 text-xs font-bold text-ivory hover:bg-line disabled:cursor-not-allowed disabled:opacity-40"
        >
          로그아웃
        </button>
      </div>
    </header>
  )
}

export default AppHeader
