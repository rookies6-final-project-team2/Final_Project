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
