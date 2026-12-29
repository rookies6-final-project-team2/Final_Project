import { useQuery } from '@tanstack/react-query'
import { fetchMe } from '../api/auth.ts'
import { ApiError } from '../api/client.ts'
import type { AuthUser } from '../types/auth.ts'

export const ME_QUERY_KEY = ['auth', 'me'] as const

/** A-03. 401은 오류가 아니라 "로그인하지 않음"(null)으로 본다 */
async function fetchMeOrNull(signal: AbortSignal): Promise<AuthUser | null> {
  try {
    return await fetchMe(signal)
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return null
    throw error
  }
}

/**
 * 로그인한 사용자 (A-03). data가 null이면 로그인하지 않은 것, undefined면 아직 모르는 것(확인 중·확인 실패)
 * 로그인·로그아웃할 때 이 값을 직접 바꾸므로 자동으로 다시 조회하지 않는다
 */
export function useMe() {
  return useQuery({
    queryKey: ME_QUERY_KEY,
    queryFn: ({ signal }) => fetchMeOrNull(signal),
    staleTime: Infinity,
    gcTime: Infinity,
  })
}

/** 관제 웹을 쓸 수 있는 사용자인지. 관제 화면의 API는 OPERATOR만 쓸 수 있다 (API 설계서 9장) */
export function isOperator(user: AuthUser | null | undefined): user is AuthUser {
  return user?.role === 'OPERATOR'
}
