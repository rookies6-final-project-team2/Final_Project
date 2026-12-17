// W-05 라벨 검토 표시·입력 규칙 (화면설계서 W-05 #3·#6~#10, 4.3 false_positive_type)
// 화면 상태와 무관한 순수 함수만 둔다
import type { EventListItem, OperatorLabel } from '../types/event.ts'
import type { EventDetail } from '../types/eventDetail.ts'
import type { FalsePositiveType, LabelPutRequest } from '../types/label.ts'
import { dispatchRecommendation, reviewStatusDisplay, vlmPhase, type StatusDisplay } from './eventDisplay.ts'

/** 오탐 원인 칩 순서와 문구 (화면설계서 W-05 #7, 4.3) */
export const FALSE_POSITIVE_TYPES: { value: FalsePositiveType; label: string }[] = [
  { value: 'mannequin', label: '마네킹' },
  { value: 'image_screen', label: '포스터·화면 속 사람' },
  { value: 'reflection_shadow', label: '반사·그림자' },
  { value: 'object', label: '사물' },
  { value: 'animal', label: '동물' },
  { value: 'other', label: '기타' },
]

/** 오탐 원인 문구. 모르는 값은 원문 */
export function falsePositiveTypeLabel(value: string | null | undefined): string {
  if (value == null) return '—'
  return FALSE_POSITIVE_TYPES.find((t) => t.value === value)?.label ?? value
}

// ── 대기열 행 (화면설계서 W-05 #3) ──

/**
 * 이 화면에서 처리한 결과. 건너뜀은 서버에 저장하지 않는다
 * 처리하지 않은 항목은 값이 없다(미입력, 현재 항목이면 검토 중)
 */
export type QueueOutcome = 'person' | 'false_positive' | 'skipped'

/** 대기열 행 상태 칩 (Figma "W-05_라벨 검토": ✓사람 / 건너뜀 / 검토 중 / 미입력) */
export function queueStatusDisplay(outcome: QueueOutcome | undefined, current: boolean): StatusDisplay {
  if (outcome === 'person') return { label: '✓ 사람', tone: 'green' }
  if (outcome === 'false_positive') return { label: '오탐', tone: 'amber' }
  if (outcome === 'skipped') return { label: '건너뜀', tone: 'gray' }
  if (current) return { label: '검토 중', tone: 'gray' }
  return { label: '미입력', tone: 'gray' }
}

type QueueItemFields = Pick<
  EventListItem,
  'type' | 'quick_status' | 'clip_status' | 'priority' | 'dispatch_needed' | 'review_status'
>

/**
 * 대기열 행의 VLM 결과 문구
 * 침입·이탈은 "VLM 사람 확인", 배회·쓰러짐은 "VLM 출동 권고/불필요" (화면설계서 W-05 #3)
 * 판정 중·실패와 오탐 의심(priority=LOW)은 Figma 시안 문구를 쓴다
 * TODO(문서 확인, #193): 판정 중·실패·오탐 의심·판정 없음 문구는 화면설계서 W-05 #3에 없다
 */
export function queueVlmText(item: QueueItemFields): string {
  const phase = vlmPhase(item)
  if (phase === 'pending') return 'VLM 판정 중'
  if (phase === 'failed') return 'VLM 판정 실패'
  if (item.priority === 'LOW') return 'VLM 오탐 의심'
  const recommendation = dispatchRecommendation(item)
  if (recommendation === 'needed') return 'VLM 출동 권고'
  if (recommendation === 'not_needed') return 'VLM 출동 불필요'
  if (item.quick_status === 'PERSON') return 'VLM 사람 확인'
  return 'VLM 판정 없음'
}

/** 대기열 행의 관제 판단 문구. 1차 대기열에는 판단 대기 이벤트도 섞인다 (12/17 결정) */
export function queueReviewText(item: QueueItemFields): string {
  return `관제 ${reviewStatusDisplay(item.review_status).label}`
}

/**
 * 출동 권고와 관제 판단이 어긋남 (배회·쓰러짐만, 화면설계서 W-05 #3 "권고·판단 불일치")
 * 권고 필요인데 출동 안 함, 또는 권고 불필요인데 출동. 판단 대기는 비교하지 않는다
 */
export function hasRecommendationMismatch(item: QueueItemFields): boolean {
  const recommendation = dispatchRecommendation(item)
  return (
    (recommendation === 'needed' && item.review_status === 'REJECTED') ||
    (recommendation === 'not_needed' && item.review_status === 'DISPATCHED')
  )
}

/**
 * 다음에 볼 항목 위치. from 뒤에서 처리하지 않은 첫 항목, 없으면 앞에서 찾고, 모두 처리했으면 -1
 * 건너뛴 항목은 다시 고르지 않는다(대기열에서 직접 누르면 다시 볼 수 있다)
 */
export function nextUnhandledIndex(
  eventIds: string[],
  outcomes: Record<string, QueueOutcome>,
  from: number,
): number {
  const n = eventIds.length
  for (let step = 1; step <= n; step++) {
    const i = (from + step) % n
    if (outcomes[eventIds[i]] == null) return i
  }
  return -1
}

// ── 입력 (화면설계서 W-05 #6~#8·#10) ──

export interface LabelDraft {
  label: OperatorLabel | null
  falsePositiveType: FalsePositiveType | null
  /** 오탐 원인이 기타일 때만 쓴다 */
  memo: string
}

export const EMPTY_DRAFT: LabelDraft = { label: null, falsePositiveType: null, memo: '' }

/** [1 사람]·[2 오탐] 선택. 사람으로 바꾸면 원인·메모를 지운다 */
export function chooseLabel(draft: LabelDraft, label: OperatorLabel): LabelDraft {
  if (label === 'PERSON') return { label, falsePositiveType: null, memo: '' }
  return { ...draft, label }
}

/** 오탐 원인 칩 선택. 기타가 아닌 원인을 고르면 메모를 지운다 (화면설계서 W-05 #8) */
export function chooseFalsePositiveType(draft: LabelDraft, type: FalsePositiveType): LabelDraft {
  return { label: 'FALSE_POSITIVE', falsePositiveType: type, memo: type === 'other' ? draft.memo : '' }
}

/** 기타 메모 입력칸을 보일지 */
export function showsMemo(draft: LabelDraft): boolean {
  return draft.label === 'FALSE_POSITIVE' && draft.falsePositiveType === 'other'
}

/** [저장하고 다음] 활성 조건: 사람, 또는 원인을 고른 오탐 (화면설계서 W-05 #10) */
export function canSaveDraft(draft: LabelDraft): boolean {
  if (draft.label === 'PERSON') return true
  return draft.label === 'FALSE_POSITIVE' && draft.falsePositiveType != null
}

/** L-01 요청 본문. 저장할 수 없는 입력이면 null. 메모는 기타일 때만, 앞뒤 공백을 빼고 비면 null */
export function toLabelRequest(draft: LabelDraft): LabelPutRequest | null {
  if (!canSaveDraft(draft) || draft.label == null) return null
  if (draft.label === 'PERSON') return { label: 'PERSON', false_positive_type: null, memo: null }
  const memo = showsMemo(draft) ? draft.memo.trim() : ''
  return { label: 'FALSE_POSITIVE', false_positive_type: draft.falsePositiveType, memo: memo || null }
}

// ── VLM 비교 (화면설계서 W-05 #9) ──

export type VlmComparison = 'match' | 'mismatch' | 'unavailable'

/**
 * 선택한 라벨과 VLM 판정 비교. 아직 고르지 않았으면 null
 * VLM이 오탐으로 본 값은 suspected_false_positive(구간 판정 성공 결과가 있으면 그 is_false_positive, 없으면 quick NOT_PERSON, API 설계서 7.2)
 * 즉시 판정이 PERSON·NOT_PERSON이 아니고 구간 판정 성공 결과도 없으면 비교할 VLM 결과가 없다
 * TODO(문서 확인, #193): VLM 결과가 없을 때 표시는 화면설계서 W-05 #9에 없다(2026-12-17 사용자 결정으로 안내 문구 표시)
 */
export function compareWithVlm(
  detail: Pick<EventDetail, 'quick' | 'clip_assessment' | 'suspected_false_positive'>,
  label: OperatorLabel | null,
): VlmComparison | null {
  if (label == null) return null
  const hasResult =
    detail.clip_assessment?.last_success != null ||
    detail.quick.status === 'PERSON' ||
    detail.quick.status === 'NOT_PERSON'
  if (!hasResult) return 'unavailable'
  const vlmSaysFalsePositive = detail.suspected_false_positive
  return (label === 'FALSE_POSITIVE') === vlmSaysFalsePositive ? 'match' : 'mismatch'
}

/** VLM 비교 문구 */
export const VLM_COMPARISON_TEXT: Record<VlmComparison, StatusDisplay> = {
  match: { label: 'VLM 판정과 일치', tone: 'green' },
  mismatch: { label: 'VLM 판정과 불일치', tone: 'amber' },
  unavailable: { label: 'VLM 판정 결과가 없어 비교할 수 없습니다.', tone: 'gray' },
}
