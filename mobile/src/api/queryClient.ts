import { focusManager, QueryClient } from '@tanstack/react-query'
import { AppState } from 'react-native'
import { ApiError } from './client'

/** 4xx는 다시 요청해도 결과가 같으므로 바로 실패로 보고, 서버·네트워크 오류만 한 번 더 시도한다 */
function shouldRetry(failureCount: number, error: Error): boolean {
  if (error instanceof ApiError && error.status < 500) return false
  return failureCount < 1
}

// 앱을 내려 두었다가 다시 열면 보고 있는 화면의 데이터를 새로 조회한다 (화면설계서 3.3)
AppState.addEventListener('change', (state) => focusManager.setFocused(state === 'active'))

export const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: shouldRetry } },
})
