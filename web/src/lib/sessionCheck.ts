import type { QueryClient } from '@tanstack/react-query'
import { recheckMe } from '../api/auth.ts'
import { ME_QUERY_KEY } from '../hooks/useMe.ts'
import type { AuthUser } from '../types/auth.ts'

let checking: Promise<void> | null = null

async function check(queryClient: QueryClient): Promise<void> {
  try {
    const user = await recheckMe()
    // 확인하는 사이에 로그아웃했으면 되살리지 않는다
    if (queryClient.getQueryData<AuthUser | null>(ME_QUERY_KEY) != null) {
      queryClient.setQueryData<AuthUser | null>(ME_QUERY_KEY, user)
    }
  } catch {
    // 401은 api/client.ts가 만료로 알린다. 서버·네트워크 오류면 로그인 상태를 알 수 없으므로 그대로 둔다
  }
}

/**
 * SSE가 완전히 끊겼을 때 세션과 역할을 다시 확인한다 (A-03, API 설계서 9장)
 * EventSource는 응답 코드를 알려 주지 않아 401(세션 만료)인지 서버 장애인지 알 수 없다
 * S-01과 S-02가 함께 끊겨도 요청은 하나만 보낸다
 */
export function recheckSession(queryClient: QueryClient): void {
  checking ??= check(queryClient).finally(() => {
    checking = null
  })
}
