import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ApiError } from '../api/client.ts'
import { createDispatch, rejectEvents } from '../api/dispatches.ts'
import { isUnsupportedApi } from '../lib/apiErrorMessage.ts'

/** dispatch = [출동](D-01), reject = [출동 안 함](D-02) */
export type ReviewKind = 'dispatch' | 'reject'

/**
 * conflict = 다른 관제 요원이 이미 처리(409), unsupported = 백엔드에 아직 없는 API(404 NOT_FOUND, 405 METHOD_NOT_ALLOWED),
 * failed = 네트워크·5xx 등 그 밖의 실패
 */
export type ReviewFailure = 'conflict' | 'unsupported' | 'failed'

/** 이미 판단된 이벤트가 섞였을 때의 오류 코드 (API 설계서 2.3·8장, 화면설계서 6장 "이미 판단됨") */
const CONFLICT_CODES = ['ALREADY_DISPATCHED', 'ALREADY_REVIEWED']

function isConflict(error: unknown): boolean {
  return error instanceof ApiError && error.status === 409 && CONFLICT_CODES.includes(error.code)
}

/**
 * 출동 확정(D-01) / 출동 안 함(D-02). 체크한 이벤트를 한 번에 보낸다 (화면설계서 W-01 #16, 12/10)
 * 성공하거나 409이면 목록을 다시 불러온 뒤에 끝난다. 그래서 팝업을 닫을 때 처리한 이벤트가 이미 목록에서 빠져 있다
 * - ['events']: 대시보드 처리할 이벤트, W-02 목록, 판단 대기 배지·카메라 타일 개수
 * - ['event', id]: 처리한 이벤트의 E-02 상세 (대시보드 선택 상태 · W-03)
 */
export function useReviewDecision(kind: ReviewKind) {
  const queryClient = useQueryClient()

  const refresh = (eventIds: string[]) =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ['events'] }),
      ...eventIds.map((id) => queryClient.invalidateQueries({ queryKey: ['event', id] })),
    ])

  const mutation = useMutation({
    mutationFn: async (eventIds: string[]) => {
      try {
        await (kind === 'dispatch' ? createDispatch(eventIds) : rejectEvents(eventIds))
      } catch (error) {
        // 409: 다른 관제 요원이 처리한 결과를 보이도록 목록을 새로고침한다 (화면설계서 W-01 #21·#25)
        if (isConflict(error)) await refresh(eventIds)
        throw error
      }
      await refresh(eventIds)
    },
  })

  const failure: ReviewFailure | null =
    mutation.error == null
      ? null
      : isConflict(mutation.error)
        ? 'conflict'
        : isUnsupportedApi(mutation.error)
          ? 'unsupported'
          : 'failed'

  return {
    submit: mutation.mutate,
    isPending: mutation.isPending,
    failure,
  }
}
