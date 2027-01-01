import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { onUnauthorized } from '../api/client.ts'
import type { AuthUser } from '../types/auth.ts'
import { LOGOUT_MUTATION_KEY } from './useLogout.ts'
import { ME_QUERY_KEY } from './useMe.ts'

/**
 * 로그인한 뒤 API가 401을 돌려주면 세션이 끝난 것으로 보고 로그인한 사용자를 비운다 (화면설계서 3.6)
 * 관제 화면이 내려가면서 S-01·S-02와 영상 연결도 함께 닫힌다
 * 돌려주는 값은 만료로 끝났는지. 로그아웃이나 처음부터 로그인하지 않은 것과 구분해 안내한다
 */
export function useSessionExpiry(): boolean {
  const queryClient = useQueryClient()
  const [expired, setExpired] = useState(false)

  useEffect(
    () =>
      onUnauthorized(() => {
        // 여러 요청이 함께 401이어도 한 번만 처리한다
        if (queryClient.getQueryData<AuthUser | null>(ME_QUERY_KEY) == null) return
        // 로그아웃하는 중의 401은 만료가 아니다. 로그아웃이 끝나면 어차피 로그인 화면으로 간다
        if (queryClient.isMutating({ mutationKey: LOGOUT_MUTATION_KEY }) > 0) return
        setExpired(true)
        queryClient.setQueryData<AuthUser | null>(ME_QUERY_KEY, null)
      }),
    [queryClient],
  )

  return expired
}
