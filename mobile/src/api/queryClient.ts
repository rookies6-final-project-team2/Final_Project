import { QueryClient } from '@tanstack/react-query'
import { ApiError } from './client'

/** 4xx는 다시 요청해도 결과가 같으므로 바로 실패로 보고, 서버·네트워크 오류만 한 번 더 시도한다 */
function shouldRetry(failureCount: number, error: Error): boolean {
  if (error instanceof ApiError && error.status < 500) return false
  return failureCount < 1
}

export const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: shouldRetry } },
})
