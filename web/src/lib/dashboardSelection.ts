// 대시보드 이벤트 선택 규칙 (화면설계서 W-01 #7·#11, 3.4 묶음 규칙). 화면 상태 없이 계산만 한다
import type { EventListItem } from '../types/event.ts'
import { computeBundles } from './eventBundles.ts'

/**
 * 이벤트를 선택했을 때 체크할 이벤트
 * - 묶음 안이면 묶음 전체(화면설계서 3.4 "묶음 안의 카드는 기본 모두 체크")
 * - TODO(임시 규칙, #85): 묶음 밖이면 그 카드만 체크. 문서에 없어 팀 확인 후 확정
 * 묶음은 목록 화면과 같게 그룹(확인 필요 / 오탐 의심)마다 따로 계산한다
 */
export function checkedForSelection(
  groups: readonly (readonly EventListItem[])[],
  eventId: string,
): Set<string> {
  for (const items of groups) {
    if (!items.some((e) => e.event_id === eventId)) continue
    const bundle = computeBundles([...items]).find((b) => b.eventIds.includes(eventId))
    return new Set(bundle ? bundle.eventIds : [eventId])
  }
  return new Set([eventId])
}

/** 표시 순서에서 delta(+1 다음, -1 이전)만큼 떨어진 이벤트. 끝을 넘으면 null */
export function neighborId(
  ordered: readonly EventListItem[],
  currentId: string | null,
  delta: 1 | -1,
): string | null {
  if (ordered.length === 0) return null
  if (currentId == null) return delta === 1 ? ordered[0].event_id : null
  const index = ordered.findIndex((e) => e.event_id === currentId)
  if (index < 0) return null
  return ordered[index + delta]?.event_id ?? null
}

/**
 * 선택한 이벤트가 목록에서 사라졌을 때(판단 완료 등) 대신 선택할 이벤트
 * TODO(임시 규칙, #85): 같은 위치의 다음 이벤트, 없으면 이전(마지막), 목록이 비면 선택 해제
 * @param index 사라지기 전 선택한 이벤트의 표시 위치
 */
export function replacementAt(ordered: readonly EventListItem[], index: number): EventListItem | null {
  if (ordered.length === 0) return null
  return ordered[Math.min(Math.max(index, 0), ordered.length - 1)]
}
