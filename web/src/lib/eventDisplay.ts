// 상태값 → 화면 문구·색 매핑 (화면설계서 4.3). W-01·W-02 등 여러 화면이 함께 쓴다
// 문서에 없는 값이 오면 원문을 회색으로 보여준다(fallback)
import type { EventListItem } from '../types/event.ts'

export type Tone = 'red' | 'amber' | 'green' | 'ivory' | 'gray'

export interface StatusDisplay {
  label: string
  tone: Tone
}

/** 칩 테두리·글자·배경 클래스. Tailwind가 찾을 수 있게 전체 클래스 이름을 그대로 적는다 */
export const toneChipClass: Record<Tone, string> = {
  red: 'border-red/60 bg-red/10 text-type-alert',
  amber: 'border-amber/60 bg-amber/10 text-amber',
  green: 'border-green/60 bg-green/10 text-green',
  ivory: 'border-line2 bg-raised text-ivory',
  gray: 'border-line2 bg-raised text-mute',
}

export type ChipWidth = 'auto' | 'sm' | 'lg'

/**
 * 칩 고정 폭. 같은 열의 칩을 모두 같은 폭으로 맞춰 열 가운데에 세운다 (글자는 가운데, 넘치면 말줄임)
 * sm: 필요·불필요, W-01 카드 상태 칩(진행 중) / lg: 판단 대기·출동 안 함·VLM 판정 중, W-01 카드 VLM 칩(VLM 판정 실패)
 */
export const chipWidthClass: Record<ChipWidth, string> = {
  auto: '',
  sm: 'w-14 justify-center',
  lg: 'w-24 justify-center',
}

/** 모든 칩 공통 모양: 테두리 1px, 높이 22px, 글자 12px (Figma 칩 높이 22) */
export const chipBaseClass =
  'inline-flex h-[22px] items-center whitespace-nowrap rounded-full border px-2 text-xs font-bold leading-none'

function lookup(
  map: Record<string, StatusDisplay>,
  value: string | null | undefined,
): StatusDisplay {
  if (value == null) return { label: '—', tone: 'gray' }
  return map[value] ?? { label: value, tone: 'gray' }
}

const TYPE_LABEL: Record<string, string> = {
  intrusion: '침입',
  loitering: '배회',
  leaving: '이탈',
  fall: '쓰러짐',
}

/** 종류 문구. 모르는 값은 원문 */
export function typeLabel(type: string | null | undefined): string {
  if (type == null) return '—'
  return TYPE_LABEL[type] ?? type
}

/**
 * 종류 칩 색. 침입만 빨강, 나머지는 회색
 * 화면설계서 4.3은 모든 종류를 빨강 테두리로 두지만 카드·목록 글자처럼 침입만 강조한다(2026-12-28 결정, #263)
 */
export function typeTone(type: string | null | undefined): Tone {
  return type === 'intrusion' ? 'red' : 'gray'
}

/**
 * 종류별 글자 색·굵기. 문서에 종류별 중요도가 없어 강사님 피드백으로 정함
 * 침입만 밝은 빨강(type-alert)으로 강조하고, 배회·이탈·쓰러짐은 기본 모양(ivory semibold)
 * 오탐 의심(priority=LOW) 이벤트도 같은 규칙을 따른다
 * Tailwind가 찾을 수 있게 전체 클래스 이름을 그대로 적는다
 */
const TYPE_TEXT_STRONG = 'font-semibold text-type-alert'
const TYPE_TEXT_NORMAL = 'font-semibold text-ivory'
const TYPE_TEXT_CLASS: Record<string, string> = {
  intrusion: TYPE_TEXT_STRONG,
  loitering: TYPE_TEXT_NORMAL,
  leaving: TYPE_TEXT_NORMAL,
  fall: TYPE_TEXT_NORMAL,
}

/**
 * 종류 글자 색·굵기 (W-01 카드·W-02 표의 맨 글자만, 칩은 그대로)
 * 우선순위와 관계없이 종류로만 정한다. 모르는 종류는 기본 모양(ivory semibold)
 */
export function typeTextClass(item: Pick<EventListItem, 'type'>): string {
  return TYPE_TEXT_CLASS[item.type] ?? TYPE_TEXT_NORMAL
}

/** 구간 판정(출동 권고)을 하는 종류: 배회·쓰러짐 */
export function hasClipAssessment(type: string): boolean {
  return type === 'loitering' || type === 'fall'
}

/**
 * 진행 상태 (ended_at 기준)
 * 화면설계서 4.3은 진행 중 회색·종료 초록이지만, 진행 중이 먼저 보이고 초록은 처리 완료 등에만 쓰도록 바꿨다(2026-12-28 결정, #263)
 */
export function stateDisplay(endedAt: number | null): StatusDisplay {
  return endedAt == null
    ? { label: '진행 중', tone: 'ivory' }
    : { label: '종료', tone: 'gray' }
}

const QUICK_STATUS: Record<string, StatusDisplay> = {
  PERSON: { label: '사람 확인', tone: 'gray' },
  NOT_PERSON: { label: '오탐 의심', tone: 'amber' },
  PENDING: { label: 'VLM 판정 중', tone: 'gray' },
  FAILED: { label: 'VLM 판정 실패', tone: 'amber' },
  TIMEOUT: { label: 'VLM 판정 실패', tone: 'amber' },
  SKIPPED: { label: '판정 없음', tone: 'gray' },
}

export function quickStatusDisplay(value: string | null | undefined) {
  return lookup(QUICK_STATUS, value)
}

const REVIEW_STATUS: Record<string, StatusDisplay> = {
  WAITING: { label: '판단 대기', tone: 'amber' },
  REJECTED: { label: '출동 안 함', tone: 'gray' },
  DISPATCHED: { label: '출동', tone: 'red' },
}

export function reviewStatusDisplay(value: string | null | undefined) {
  return lookup(REVIEW_STATUS, value)
}

const DISPATCH_STATUS: Record<string, StatusDisplay> = {
  PENDING: { label: '배치 대기', tone: 'gray' },
  PROCESSING: { label: '발송 중', tone: 'gray' },
  SENT: { label: '출동 중', tone: 'red' },
  COMPLETED: { label: '처리 완료', tone: 'green' },
}

export function dispatchStatusDisplay(value: string | null | undefined) {
  return lookup(DISPATCH_STATUS, value)
}

const PRIORITY_GROUP: Record<string, StatusDisplay> = {
  NORMAL: { label: '확인 필요', tone: 'red' },
  LOW: { label: '오탐 의심', tone: 'amber' },
}

export function priorityGroupDisplay(value: string | null | undefined) {
  return lookup(PRIORITY_GROUP, value)
}

export type DispatchRecommendation = 'needed' | 'not_needed' | 'none'

/** 출동 권고 칸: 배회·쓰러짐의 dispatch_needed만 본다. 침입·이탈·미판정은 "—" */
export function dispatchRecommendation(
  item: Pick<EventListItem, 'type' | 'dispatch_needed'>,
): DispatchRecommendation {
  if (!hasClipAssessment(item.type)) return 'none'
  if (item.dispatch_needed === true) return 'needed'
  if (item.dispatch_needed === false) return 'not_needed'
  return 'none'
}

export type VlmPhase = 'pending' | 'failed' | 'done'

/**
 * VLM 진행 상태 (화면설계서 W-02 #9)
 * 판정 중: 즉시 판정 PENDING, 또는 배회·쓰러짐의 구간 판정 PENDING
 * 실패: 같은 조건에서 FAILED·TIMEOUT
 */
export function vlmPhase(
  item: Pick<EventListItem, 'type' | 'quick_status' | 'clip_status'>,
): VlmPhase {
  const clip = hasClipAssessment(item.type) ? item.clip_status : null
  if (item.quick_status === 'PENDING' || clip === 'PENDING') return 'pending'
  const failed = (s: string | null) => s === 'FAILED' || s === 'TIMEOUT'
  if (failed(item.quick_status) || failed(clip)) return 'failed'
  return 'done'
}

/**
 * 카드의 VLM 상태 칩 (화면설계서 W-01 #8, 4.3 quick_status)
 * 배회·쓰러짐의 구간 판정이 진행 중·실패면 즉시 판정 결과보다 그 상태를 먼저 보여 준다
 */
export function vlmStatusDisplay(
  item: Pick<EventListItem, 'type' | 'quick_status' | 'clip_status'>,
): StatusDisplay {
  const phase = vlmPhase(item)
  if (phase === 'pending') return QUICK_STATUS.PENDING
  if (phase === 'failed') return QUICK_STATUS.FAILED
  return quickStatusDisplay(item.quick_status)
}

/** 목록의 VLM 요약 칸. summary가 있으면 그대로, 없으면 진행 상태 문구 */
export function summaryText(
  item: Pick<EventListItem, 'type' | 'quick_status' | 'clip_status' | 'summary'>,
): { text: string; muted: boolean } {
  if (item.summary) return { text: item.summary, muted: false }
  const phase = vlmPhase(item)
  if (phase === 'pending') return { text: '판정 중…', muted: true }
  if (phase === 'failed')
    return { text: 'VLM 판정 실패 · 직접 확인 필요', muted: true }
  return { text: '—', muted: true }
}

/** 목록의 관제 판단 칸. 대기 중이고 VLM 판정 중이면 "VLM 판정 중" */
export function reviewCellDisplay(
  item: Pick<
    EventListItem,
    'type' | 'quick_status' | 'clip_status' | 'review_status'
  >,
): StatusDisplay {
  if (item.review_status === 'WAITING' && vlmPhase(item) === 'pending') {
    return { label: 'VLM 판정 중', tone: 'gray' }
  }
  return reviewStatusDisplay(item.review_status)
}
