import { useMutation } from '@tanstack/react-query'
import { login, logout } from '../api/auth.ts'
import { ApiError } from '../api/client.ts'
import { isUnsupportedApi } from '../lib/apiErrorMessage.ts'
import type { AuthUser, LoginRequest } from '../types/auth.ts'

/** 로그인은 됐지만 관제 요원(OPERATOR)이 아닌 계정 */
export class NotOperatorError extends Error {
  constructor() {
    super('관제 요원 계정이 아닙니다.')
    this.name = 'NotOperatorError'
  }
}

/**
 * 로그인 실패 종류
 * - credentials: 401 아이디 또는 비밀번호가 다름
 * - role: 관제 요원이 아닌 계정
 * - unsupported: 백엔드에 아직 없는 API(404 NOT_FOUND, 405 METHOD_NOT_ALLOWED)
 * - failed: 네트워크·5xx 등 나머지
 */
export type LoginFailure = 'credentials' | 'role' | 'unsupported' | 'failed'

export function loginFailure(error: unknown): LoginFailure | null {
  if (error == null) return null
  if (error instanceof NotOperatorError) return 'role'
  if (isUnsupportedApi(error)) return 'unsupported'
  if (error instanceof ApiError && error.status === 401) return 'credentials'
  return 'failed'
}

/**
 * A-01 로그인 (화면설계서 W-00 #4, API 설계서 9장)
 * TODO(팀 확인, #266): 관제 요원이 아닌 계정의 처리는 문서에 없다.
 * 관제 화면의 API 권한이 없으므로(API 설계서 9장) 방금 만든 세션을 A-02로 지우고 막는다
 */
async function loginAsOperator(body: LoginRequest): Promise<AuthUser> {
  const user = await login(body)
  if (user.role !== 'OPERATOR') {
    // 세션을 지우지 못해도 안내는 같다
    await logout().catch(() => {})
    throw new NotOperatorError()
  }
  return user
}

export function useLogin() {
  return useMutation({ mutationFn: loginAsOperator })
}
