import { useQueries } from '@tanstack/react-query'
import { fetchEvents } from '../api/events.ts'
import type { EventListQuery } from '../types/event.ts'

export interface CameraEventCounts {
  /** 판단 대기 중이면서 진행 중(ended_at=null)인 이벤트 수. 모르면 undefined */
  openWaiting?: number
  /** 판단 대기 이벤트 수(진행 중 + 종료). 모르면 undefined */
  waiting?: number
}

/** 건수만 필요하므로 한 건만 받고 total_count를 쓴다 */
function countQuery(cameraId: string, open: boolean): EventListQuery {
  return {
    camera_id: [cameraId],
    review_status: ['WAITING'],
    state: open ? 'open' : undefined,
    size: 1,
    include_total: true,
  }
}

/**
 * 카메라 타일 상태 배지용 건수 (화면설계서 W-01 #3 "E-01 camera_id별 집계")
 * TODO(임시 규칙, #85): 문서에 집계 기준이 없어 "이벤트 n"은 판단 대기 중인 진행 중 이벤트만 센다. 팀 확인 후 확정
 */
export function useCameraEventCounts(cameraIds: string[]): Record<string, CameraEventCounts> {
  const queries = cameraIds.flatMap((id) => [countQuery(id, true), countQuery(id, false)])
  const results = useQueries({
    queries: queries.map((query) => ({
      queryKey: ['events', query],
      queryFn: ({ signal }: { signal: AbortSignal }) => fetchEvents(query, signal),
    })),
  })

  const counts: Record<string, CameraEventCounts> = {}
  cameraIds.forEach((id, i) => {
    counts[id] = {
      openWaiting: results[i * 2]?.data?.total_count,
      waiting: results[i * 2 + 1]?.data?.total_count,
    }
  })
  return counts
}
