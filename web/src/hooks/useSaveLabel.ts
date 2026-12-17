import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ApiError } from '../api/client.ts'
import { putEventLabel } from '../api/labels.ts'
import { isUnsupportedApi } from '../lib/apiErrorMessage.ts'
import type { LabelPutRequest } from '../types/label.ts'

export interface SaveLabelVariables {
  eventId: string
  body: LabelPutRequest
}

/**
 * 저장 실패 종류
 * - invalid: 400 INVALID_PARAMETER·404 EVENT_NOT_FOUND 등 4xx. 서버 message를 보여 준다
 * - unsupported: 백엔드에 아직 없는 API(404 NOT_FOUND, 405 METHOD_NOT_ALLOWED)
 * - failed: 네트워크·5xx
 */
export type SaveLabelFailure = 'invalid' | 'unsupported' | 'failed'

export function saveLabelFailure(error: unknown): SaveLabelFailure | null {
  if (error == null) return null
  if (isUnsupportedApi(error)) return 'unsupported'
  if (error instanceof ApiError && error.status < 500) return 'invalid'
  return 'failed'
}

/**
 * L-01 라벨 저장 (화면설계서 W-05 #10, API 설계서 7.5)
 * 성공하면 다시 불러온다
 * - ['event', id]: 저장한 이벤트의 E-02 상세 (operator_label)
 * - ['events']: W-02 목록·라벨 미입력 건수
 * W-05 대기열(['label-queue', ...])은 순서를 지키려고 다시 불러오지 않는다 (useLabelQueue)
 */
export function useSaveLabel() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ eventId, body }: SaveLabelVariables) => putEventLabel(eventId, body),
    onSuccess: (_data, { eventId }) =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ['event', eventId] }),
        queryClient.invalidateQueries({ queryKey: ['events'] }),
      ]),
  })
}
