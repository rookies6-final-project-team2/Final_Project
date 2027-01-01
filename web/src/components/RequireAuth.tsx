import { useEffect } from 'react'
import { Navigate, Outlet } from 'react-router'
import { useSessionExpiry } from '../hooks/useSessionExpiry.ts'
import { isOperator, useMe } from '../hooks/useMe.ts'
import { isUnsupportedApi, UNSUPPORTED_MESSAGE } from '../lib/apiErrorMessage.ts'

/** 로그인 화면으로 보낼 때 함께 넘기는 값 */
export interface LoginLocationState {
  /** 로그인이 만료되어 왔으면 true. 로그인 화면에 안내한다 */
  sessionExpired?: boolean
}

/**
 * TODO(임시 규칙, #266): 로그인 확인(A-03)이 서버·네트워크 오류로 실패했을 때의 화면은 화면설계서에 없다
 * 로그인하지 않은 것과 다르므로 로그인 화면으로 보내지 않고, 6장 "서버 오류" 문구와 [다시 시도]를 보인다
 */
const SERVER_ERROR_MESSAGE = '일시적인 오류가 발생했습니다. 다시 시도하십시오.'

/**
 * 로그인한 관제 요원에게만 안쪽 화면을 보인다. 아니면 로그인 화면으로 보낸다 (화면설계서 2.1)
 * 확인이 끝나기 전에는 안쪽 화면을 그리지 않아 다른 API와 SSE도 시작하지 않는다
 */
function RequireAuth() {
  const me = useMe()
  const expired = useSessionExpiry()

  // 로그아웃한 뒤 [뒤로]를 누르면 브라우저가 로그인했을 때의 페이지를 그대로 되살릴 수 있다
  // 되살아난 페이지는 이미 끊긴 연결과 예전 데이터를 갖고 있으므로, 새로고침해서 로그인 확인부터 다시 한다
  useEffect(() => {
    const onPageShow = (e: PageTransitionEvent) => {
      if (e.persisted) window.location.reload()
    }
    window.addEventListener('pageshow', onPageShow)
    return () => window.removeEventListener('pageshow', onPageShow)
  }, [])

  if (isOperator(me.data)) return <Outlet />
  if (me.data !== undefined) {
    return <Navigate to="/login" replace state={expired ? ({ sessionExpired: true } satisfies LoginLocationState) : null} />
  }

  return (
    <main className="flex min-h-screen min-w-[1260px] flex-col items-center justify-center gap-4 bg-night px-6 text-center">
      <h1 className="sr-only">VLM 영상 관제</h1>
      {me.isPending ? (
        <p className="text-sm text-mute">불러오는 중입니다.</p>
      ) : (
        <>
          <p role="alert" className="text-sm text-ivory">
            {isUnsupportedApi(me.error) ? UNSUPPORTED_MESSAGE : SERVER_ERROR_MESSAGE}
          </p>
          <button
            type="button"
            onClick={() => void me.refetch()}
            disabled={me.isFetching}
            className="h-9 rounded-full border border-line2 px-5 text-sm font-bold text-ivory hover:bg-line disabled:cursor-not-allowed disabled:opacity-40"
          >
            다시 시도
          </button>
        </>
      )}
    </main>
  )
}

export default RequireAuth
