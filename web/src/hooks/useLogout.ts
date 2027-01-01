import { useMutation, useQueryClient } from '@tanstack/react-query'
import { logout } from '../api/auth.ts'
import { ApiError } from '../api/client.ts'
import type { AuthUser } from '../types/auth.ts'
import { ME_QUERY_KEY } from './useMe.ts'

export const LOGOUT_MUTATION_KEY = ['auth', 'logout'] as const

/** A-02. 401은 세션이 이미 끝난 것이므로 로그아웃된 것으로 본다 */
async function endSession(): Promise<void> {
  try {
    await logout()
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return
    throw error
  }
}

/**
 * 로그아웃 (화면설계서 3.6). 성공하면 로그인한 사용자를 비우고, RequireAuth가 로그인 화면으로 보낸다
 * 실패하면(네트워크·5xx) 세션이 서버에 남아 있으므로 화면에 그대로 둔다
 */
export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationKey: LOGOUT_MUTATION_KEY,
    mutationFn: endSession,
    onSuccess: () => {
      queryClient.setQueryData<AuthUser | null>(ME_QUERY_KEY, null)
    },
  })
}
