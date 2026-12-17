import { useEffect } from 'react'
import { useBlocker } from 'react-router'

/**
 * 저장 안 한 변경이 있을 때 다른 화면·다른 카메라로 옮기기 전에 확인한다 (W-04)
 * - 앱 안 이동(메뉴, 카메라 버튼): 이동을 멈추고 blocker로 확인 팝업을 띄운다
 * - 새로고침·탭 닫기: 브라우저 기본 확인창(beforeunload)
 * TODO(임시 규칙, #185): 저장 안 한 변경이 있을 때의 이동 확인은 화면설계서에 없다
 */
export function useUnsavedChangesBlocker(dirty: boolean) {
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) => dirty && currentLocation.pathname !== nextLocation.pathname,
  )

  useEffect(() => {
    if (!dirty) return
    const onBeforeUnload = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', onBeforeUnload)
    return () => window.removeEventListener('beforeunload', onBeforeUnload)
  }, [dirty])

  return blocker
}
