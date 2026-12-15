import { useQuery } from '@tanstack/react-query'
import { ApiError } from '../api/client.ts'
import { fetchEventDetections } from '../api/events.ts'
import type { EventDetections } from '../types/eventDetections.ts'

/** 프레임을 시각순으로 맞춘다 (문서에 순서 약속이 없어 화면에서 정렬) */
function sortFrames(data: EventDetections): EventDetections {
  return { ...data, frames: [...data.frames].sort((a, b) => a.ts - b.ts) }
}

/**
 * E-03 이벤트 대상 한 명의 재생 범위 bbox. enabled가 false면 조회하지 않는다 (재생할 영상이 없을 때)
 * 키가 ['event', id, ...]라서 S-01 event.updated로 E-02를 무효화할 때 함께 다시 불러온다 (종료되면 재생 범위가 바뀜)
 * 실패하면 화면은 박스만 숨기고 영상은 그대로 재생한다
 */
export function useEventDetections(eventId: string | null, enabled: boolean) {
  return useQuery({
    queryKey: ['event', eventId, 'detections'],
    queryFn: ({ signal }) => fetchEventDetections(eventId as string, signal),
    enabled: eventId != null && enabled,
    select: sortFrames,
    retry: (failureCount, error) =>
      !(error instanceof ApiError && error.status === 404) && failureCount < 2,
  })
}
