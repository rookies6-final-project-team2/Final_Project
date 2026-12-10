import { NavLink, useLocation, useNavigate } from 'react-router'

const menuBase = 'flex h-full items-center border-b-2 text-sm font-bold'
const menuActive = 'border-ivory text-ivory'
const menuInactive = 'border-transparent text-mute hover:text-ivory'

// 공통 헤더 (화면설계서 3.1): 높이 60, 로고, 메뉴 3개(현재 메뉴 밑줄), 사용자·로그아웃
function AppHeader() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const isRoiActive = pathname.startsWith('/roi/')

  return (
    <header className="flex h-15 items-center gap-10 border-b border-line bg-panel px-6">
      <span className="text-base font-bold">VLM 영상 관제</span>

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
        {/* TODO: C-01 연동 후 첫 카메라로 교체. 밑줄은 /roi/* 전체에서 표시 */}
        <NavLink
          to="/roi/cam1"
          className={`${menuBase} ${isRoiActive ? menuActive : menuInactive}`}
        >
          ROI 설정
        </NavLink>
      </nav>

      <div className="ml-auto flex items-center gap-4">
        {/* TODO: A-03 연동 후 실제 사용자명·역할 표시 */}
        <span className="text-sm text-mute">관제 요원 · OPERATOR</span>
        {/* TODO: A-02 로그아웃 연동 */}
        <button
          type="button"
          onClick={() => navigate('/login')}
          className="rounded border border-line2 px-3 py-1.5 text-sm text-ivory hover:bg-raised"
        >
          로그아웃
        </button>
      </div>
    </header>
  )
}

export default AppHeader
