import { useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { Navigate, useLocation } from 'react-router'
import LoginForm from '../components/login/LoginForm.tsx'
import ServiceIntro from '../components/login/ServiceIntro.tsx'
import type { LoginLocationState } from '../components/RequireAuth.tsx'
import { isOperator, ME_QUERY_KEY, useMe } from '../hooks/useMe.ts'

// W-00 로그인 (화면설계서 5장). 공통 헤더 없이 표시한다
// 로그인하면 늘 대시보드로 간다 (화면설계서 2.1)
// TODO(팀 확인, #266): 이미 로그인했을 때 대시보드로 보내는 것은 문서에 없다
function LoginPage() {
  const me = useMe()

  if (isOperator(me.data)) return <Navigate to="/" replace />
  // 이미 로그인한 사용자에게 로그인 입력이 잠깐 보이지 않게, 확인하는 동안은 배경만 둔다. 확인에 실패하면 입력을 보인다
  if (me.isPending) return <main className="min-h-screen min-w-[1260px] bg-night" />
  return <LoginScreen />
}

function LoginScreen() {
  const queryClient = useQueryClient()
  const state = useLocation().state as LoginLocationState | null

  // 앞 사용자가 보던 데이터를 지운다. 관제 화면이 모두 닫힌 뒤라 지워도 다시 조회하지 않는다
  useEffect(() => {
    queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== ME_QUERY_KEY[0] })
  }, [queryClient])

  return (
    // 공통 헤더(본문 main)를 쓰지 않으므로 화면 자체를 main으로 둔다
    <main className="flex min-h-screen min-w-[1260px] bg-night">
      <ServiceIntro />
      <div className="flex grow items-center justify-center py-12">
        <LoginForm sessionExpired={state?.sessionExpired === true} />
      </div>
    </main>
  )
}

export default LoginPage
