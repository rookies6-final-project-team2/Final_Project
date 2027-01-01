import { useMemo } from 'react'
import type { EventListQuery } from '../types/event.ts'
import { useEventList } from './useEventList.ts'

/**
 * 2×2 강조 대상을 찾는 E-01 조회. 진행 중(state=open)인 이탈 외 유형 (이탈은 순간 이벤트라 강조 없음)
 * 판단 여부와 관계없이 진행 중이면 강조한다(화면설계서 W-01 #4 "진행 중 이벤트 대상")
 * TODO(임시 규칙, #146): 진행 중 이벤트가 100건을 넘으면 101번째부터는 강조하지 않는다 (다음 페이지를 부르지 않음)
 */
const OPEN_EVENTS_QUERY: EventListQuery = {
  state: 'open',
  type: ['intrusion', 'loitering', 'fall'],
  size: 100,
}

export const NO_HIGHLIGHT: ReadonlySet<number> = new Set()

/**
 * 카메라별 강조 track_id (화면설계서 W-01 #4, API 설계서 4.1)
 * - 같은 카메라·같은 track_id만 빨강. 두 카메라에 같은 track_id가 있어도 이벤트가 난 카메라만
 * - 이벤트가 끝나면(ended_at) 목록에서 빠져 흰색으로 돌아간다. 목록은 S-01 알림마다 다시 불러온다(['events'] 무효화)
 * 조회가 실패하면 강조 없이(모두 흰색) 박스만 그린다
 */
export function useHighlightTracks(): ReadonlyMap<string, ReadonlySet<number>> {
  const { data } = useEventList(OPEN_EVENTS_QUERY)
  return useMemo(() => {
    const byCamera = new Map<string, Set<number>>()
    for (const event of data?.items ?? []) {
      // 이벤트 목록 갱신 사이 끝난 이벤트가 남아 있을 수 있어 한 번 더 거른다
      if (event.ended_at != null || event.type === 'leaving') continue
      let tracks = byCamera.get(event.camera_id)
      if (tracks == null) {
        tracks = new Set()
        byCamera.set(event.camera_id, tracks)
      }
      tracks.add(event.track_id)
    }
    return byCamera
  }, [data])
}
