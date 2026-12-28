import { NavLink, useLocation, useNavigate } from 'react-router'
import { useCameras } from '../hooks/useCameras.ts'

const menuBase = 'flex h-full items-center border-b-2 text-sm font-bold'
const menuActive = 'border-ivory text-ivory'
const menuInactive = 'border-transparent text-mute hover:text-ivory'

interface AppHeaderProps {
  /** S-01 SSE가 끊겨 재연결 중이면 true (화면설계서 6장 "SSE 끊김") */
  streamLost?: boolean
}

// 공통 헤더 (화면설계서 3.1): 높이 60, 로고, 메뉴 4개(현재 메뉴 밑줄), 사용자·로그아웃
// SSE가 끊기면 사용자 이름 왼쪽에 "실시간 연결 끊김 · 재연결 중"을 보이고, 다시 연결되면 지운다
function AppHeader({ streamLost = false }: AppHeaderProps) {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  // [ROI 설정]은 C-01 첫 카메라의 W-04로 간다. 목록을 받기 전이면 /roi가 받은 뒤 옮겨 준다
  const firstCamera = useCameras().data?.items[0]
  const roiPath = firstCamera == null ? '/roi' : `/roi/${encodeURIComponent(firstCamera.camera_id)}`
  const isRoiActive = pathname === '/roi' || pathname.startsWith('/roi/')

  return (
    <header className="flex h-15 items-center gap-10 border-b border-line bg-panel px-6">
      <span className="flex items-center gap-2.5">
        {/* 로고 표시: 빨간 테두리 원 + 가운데 빨간 점 (Figma 디자인 v0.3 헤더) */}
        <span
          aria-hidden
          className="flex size-[22px] items-center justify-center rounded-full border-2 border-red"
        >
          <span className="size-2 rounded-full bg-red" />
        </span>
        <span className="text-base font-bold">VLM 영상 관제</span>
      </span>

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
        {/* TODO: A-03 연동 후 실제 사용자명·역할 표시 */}
        <span className="text-sm">
          <span className="font-bold text-ivory">관제요원1</span>
          <span className="text-mute"> · 관제 요원</span>
        </span>
        {/* TODO: A-02 로그아웃 연동 */}
        <button
          type="button"
          onClick={() => navigate('/login')}
          className="h-8 rounded-full border border-line2 px-4 text-xs font-bold text-ivory hover:bg-line"
        >
          로그아웃
        </button>
      </div>
    </header>
  )
}

export default AppHeader
