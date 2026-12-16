// 녹화 영상의 재생 시각에 그릴 대상 bbox 찾기 (화면설계서 W-03 #3, API 설계서 7.3, 영상 스트림 명세서 6장)
// E-03은 이벤트 대상 한 명의 프레임만 준다. 공백에서는 이전 박스를 지운다
import type { TimeRange } from '../types/eventDetail.ts'
import type { Bbox, EventDetections } from '../types/eventDetections.ts'

/**
 * 가장 가까운 이전 프레임이 이보다 오래되면 박스를 숨긴다 (프레임이 드문 구간에서 박스가 멈춰 남지 않게)
 * TODO(임시 규칙, #164): 기준 시간은 문서에 없다. 실측 후 조정
 */
export const DETECTION_STALE_MS = 500

/**
 * ts에 그릴 bbox. 숨기는 경우 null
 * - E-03 검출 공백(gaps) 또는 녹화 공백(clip.gaps) 안
 * - ts 이전 프레임이 없거나, 그 프레임의 bbox가 null(대상이 보이지 않음)이거나, DETECTION_STALE_MS보다 오래됨
 * frames는 ts 오름차순이어야 한다 (useEventDetections가 정렬)
 */
export function detectionAt(
  detections: EventDetections,
  ts: number,
  clipGaps: readonly TimeRange[] = [],
): Bbox | null {
  if (detections.gaps.some((g) => ts >= g.start_ts && ts < g.end_ts)) return null
  if (clipGaps.some((g) => ts >= g.start_at && ts < g.end_at)) return null

  // ts 이하인 마지막 프레임 (이진 탐색)
  const frames = detections.frames
  let low = 0
  let high = frames.length - 1
  let found = -1
  while (low <= high) {
    const mid = (low + high) >> 1
    if (frames[mid].ts <= ts) {
      found = mid
      low = mid + 1
    } else {
      high = mid - 1
    }
  }
  if (found < 0) return null
  const frame = frames[found]
  if (ts - frame.ts > DETECTION_STALE_MS) return null
  return frame.bbox
}
