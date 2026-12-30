import { useMutation, useQueryClient } from '@tanstack/react-query'
import { login, logout } from '../api/auth'
import { ApiError } from '../api/client'
import { useSession } from '../session/SessionContext'
import type { AuthUser, LoginRequest } from '../types/auth'

/** 로그인은 됐지만 출동 요원(RESPONDER)이 아닌 계정 */
class NotResponderError extends Error {}

/**
 * 로그인 실패 종류
 * - credentials: 401 아이디 또는 비밀번호가 다름
 * - role: 출동 요원이 아닌 계정
 * - failed: 네트워크·5xx 등 나머지
 */
export type LoginFailure = 'credentials' | 'role' | 'failed'

export function loginFailure(error: Error | null): LoginFailure | null {
  if (error === null) return null
  if (error instanceof NotResponderError) return 'role'
  if (error instanceof ApiError && error.status === 401) return 'credentials'
  return 'failed'
}

/** A-01 로그인. 출동 요원이 아니면 방금 만든 세션을 A-02로 지우고 막는다 (화면설계서 M-00 4번) */
async function loginAsResponder(body: LoginRequest): Promise<AuthUser> {
  const user = await login(body)
  if (user.role !== 'RESPONDER') {
    // 세션을 지우지 못해도 안내는 같다
    await logout().catch(() => {})
    throw new NotResponderError()
  }
  return user
}

export function useLogin() {
  const queryClient = useQueryClient()
  const { setUser } = useSession()
  return useMutation({
    mutationFn: loginAsResponder,
    onSuccess: (user) => {
      // 앞서 쓰던 사람의 출동이 보이지 않게 비운다
      queryClient.removeQueries()
      setUser(user)
    },
  })
}
