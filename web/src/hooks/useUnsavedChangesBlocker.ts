import { useEffect, useState } from 'react'
import { useBlocker } from 'react-router'
import { registerLeaveGuard } from '../lib/leaveGuard.ts'

/** 떠나기 전 확인. null이면 물어볼 것이 없다 */
export interface LeavePrompt {
  action: 'move' | 'logout'
  onProceed: () => void
  onCancel: () => void
}

/**
 * 저장 안 한 변경이 있을 때 다른 화면·다른 카메라로 옮기기 전에 확인한다 (W-04)
 * - 앱 안 이동(메뉴, 카메라 버튼): 이동을 멈추고 확인 팝업을 띄운다
 * - 로그아웃: 서버에 요청하기 전에 같은 팝업을 띄운다
 * - 새로고침·탭 닫기: 브라우저 기본 확인창(beforeunload)
 * 로그인 화면으로 갈 때는 묻지 않는다. 로그아웃은 이미 물었고, 세션이 끝났으면 남아 있을 수 없다
 * TODO(임시 규칙, #185): 저장 안 한 변경이 있을 때의 이동 확인은 화면설계서에 없다
 */
export function useUnsavedChangesBlocker(dirty: boolean): LeavePrompt | null {
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty && currentLocation.pathname !== nextLocation.pathname && nextLocation.pathname !== '/login',
  )
  const [logoutAction, setLogoutAction] = useState<(() => void) | null>(null)

  useEffect(() => {
    if (!dirty) return
    const onBeforeUnload = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', onBeforeUnload)
    const unregister = registerLeaveGuard((proceed) => setLogoutAction(() => proceed))
    return () => {
      window.removeEventListener('beforeunload', onBeforeUnload)
      unregister()
    }
  }, [dirty])

  if (logoutAction != null) {
    return {
      action: 'logout',
      onProceed: () => {
        setLogoutAction(null)
        logoutAction()
      },
      onCancel: () => setLogoutAction(null),
    }
  }
  if (blocker.state === 'blocked') {
    return { action: 'move', onProceed: () => blocker.proceed(), onCancel: () => blocker.reset() }
  }
  return null
}
