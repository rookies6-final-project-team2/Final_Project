// 출동·출동 안 함 확인 팝업의 대상 요약 계산 (화면설계서 W-01 #19·#23)
import type { EventListItem } from '../types/event.ts'

/**
 * 팝업에 넘기는 이벤트. W-01(E-01 목록 행)과 W-03(E-02 상세) 둘 다 넣을 수 있게 공통 필드만 받는다
 */
export type ReviewTarget = Pick<
  EventListItem,
  'event_id' | 'type' | 'camera_id' | 'camera_name' | 'started_at'
>

export interface ReviewTargetSummary {
  /** 겹치지 않는 유형. 처음 나온 순서 */
  types: string[]
  /** 체크는 같은 카메라끼리만 되므로 첫 이벤트의 카메라 */
  cameraName: string
  count: number
  /** 첫·마지막 발생 시각(started_at). 1건이면 같은 값 */
  firstAt: number | null
  lastAt: number | null
}

export function summarizeTargets(targets: readonly ReviewTarget[]): ReviewTargetSummary {
  const types = [...new Set(targets.map((t) => t.type))]
  const starts = targets.map((t) => t.started_at)
  const first = targets[0]
  return {
    types,
    cameraName: first ? (first.camera_name ?? first.camera_id) : '—',
    count: targets.length,
    firstAt: starts.length > 0 ? Math.min(...starts) : null,
    lastAt: starts.length > 0 ? Math.max(...starts) : null,
  }
}
