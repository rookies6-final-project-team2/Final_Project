// 동시 발생 묶음 계산 (화면설계서 3.4 묶음 규칙). W-01·W-02가 함께 쓴다
import type { EventListItem } from '../types/event.ts'

/**
 * 묶음 기준 시간(발생 시각 차이). 설정값
 * TODO(팀 확인, #55): 테스트 영상으로 조정 (화면설계서 8장 미결 #1 묶음 기준 시간)
 */
export const BUNDLE_WINDOW_MS = 30_000

export interface EventBundle {
  cameraId: string
  eventIds: string[]
  /** 표시 순서 기준 첫 행 index (포함) */
  start: number
  /** 표시 순서 기준 마지막 행 index (포함) */
  end: number
}

/**
 * 표시 순서대로 놓인 행에서, 이웃한 같은 camera_id 행의 발생 시각 차이가 windowMs 이내면 이어 붙인다
 * (A-B 20초, B-C 20초면 A-B-C 한 묶음). 2건 이상인 것만 묶음으로 돌려준다
 */
export function computeBundles(
  items: Pick<EventListItem, 'event_id' | 'camera_id' | 'started_at'>[],
  windowMs: number = BUNDLE_WINDOW_MS,
): EventBundle[] {
  const bundles: EventBundle[] = []
  let start = 0

  const close = (end: number) => {
    if (end > start) {
      bundles.push({
        cameraId: items[start].camera_id,
        eventIds: items.slice(start, end + 1).map((e) => e.event_id),
        start,
        end,
      })
    }
  }

  for (let i = 1; i <= items.length; i++) {
    const prev = items[i - 1]
    const cur = items[i]
    const linked =
      cur != null &&
      cur.camera_id === prev.camera_id &&
      Math.abs(cur.started_at - prev.started_at) <= windowMs
    if (!linked) {
      close(i - 1)
      start = i
    }
  }
  return bundles
}

/** 묶음 단위로 나눈 표시 구간. 묶음이 아닌 항목은 단일 항목 */
export type Segment<T> =
  | { kind: 'item'; item: T }
  | { kind: 'bundle'; bundle: EventBundle; items: T[] }

/** 표시 순서대로 놓인 항목을 computeBundles 결과로 나눈다 (W-02 행, W-01 카드) */
export function toSegments<T>(items: T[], bundles: EventBundle[]): Segment<T>[] {
  const segments: Segment<T>[] = []
  let i = 0
  for (const bundle of bundles) {
    for (; i < bundle.start; i++) segments.push({ kind: 'item', item: items[i] })
    segments.push({
      kind: 'bundle',
      bundle,
      items: items.slice(bundle.start, bundle.end + 1),
    })
    i = bundle.end + 1
  }
  for (; i < items.length; i++) segments.push({ kind: 'item', item: items[i] })
  return segments
}
