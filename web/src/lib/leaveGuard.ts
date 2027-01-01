type LeaveGuard = (proceed: () => void) => void

let currentGuard: LeaveGuard | null = null

/** 화면을 떠나기 전에 확인할 화면이 등록한다. 돌려받은 함수를 부르면 등록을 지운다 */
export function registerLeaveGuard(guard: LeaveGuard): () => void {
  currentGuard = guard
  return () => {
    if (currentGuard === guard) currentGuard = null
  }
}

/**
 * 확인할 화면이 있으면 먼저 물어보고, 사용자가 계속하기로 하면 action을 실행한다. 없으면 바로 실행한다
 * 로그아웃처럼 화면 이동보다 먼저 서버에 요청해야 해서 라우터의 이동 확인을 쓸 수 없는 동작에 쓴다
 */
export function runAfterLeaveCheck(action: () => void): void {
  if (currentGuard == null) action()
  else currentGuard(action)
}
