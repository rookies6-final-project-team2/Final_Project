import type { DispatchListStatus, DispatchPage } from '../types/dispatch'
import { request } from './client'

interface DispatchQuery {
  status: DispatchListStatus
  cursor?: string
  size?: number
}

/** D-03 나에게 배치된 출동 목록 */
export function getDispatches({ status, cursor, size }: DispatchQuery): Promise<DispatchPage> {
  return request({ method: 'GET', path: '/dispatches', query: { status, cursor, size } })
}

/** D-04 처리 완료. 이미 완료한 출동에 다시 보내도 성공한다. 응답 본문은 쓰지 않는다 */
export function completeDispatch(dispatchId: string): Promise<void> {
  return request({
    method: 'POST',
    path: `/dispatches/${encodeURIComponent(dispatchId)}/complete`,
  })
}
