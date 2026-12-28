// W-03 이벤트 상세 표시 규칙 (화면설계서 W-03 #1·#6·#8·#9 "관제 판단 상태" 표, 4.3 상태값 표시 매핑)
// 문서에 없는 값이 오면 원문을 회색으로 보여 준다(fallback)
import type { EventDetail, EventDispatch, EventReview } from '../types/eventDetail.ts'
import { dispatchStatusDisplay, type StatusDisplay } from './eventDisplay.ts'

/**
 * UUID 축약. Figma 디자인 v0.3 예시 "3f1c2a9e…4b11"처럼 앞 8자리…뒤 4자리, 짧은 ID는 그대로
 * - 이동 경로의 "event_id 축약" (화면설계서 W-03 #1)
 * - 출동 ID (dispatch_id는 UUID v4, API 설계서 2.1). 화면은 전체 ID를 title로 함께 둔다
 */
export function shortId(id: string): string {
  return id.length > 14 ? `${id.slice(0, 8)}…${id.slice(-4)}` : id
}

/**
 * 출동 요원 칸 (화면설계서 W-03 #9)
 * - assignee가 있으면 그 값
 * - 없고 dispatch.status=PENDING이면 "배치 대기" (API 설계서 8장: 대기자가 없으면 PENDING과 assignee=null)
 * - 그 밖에 없으면 "—"
 *   TODO(백엔드 E-02 1차 assignee 미구현, #164): E-02 1차(PR #170)는 assignee가 항상 null이라 SENT·COMPLETED에서도 비어 있다
 */
export function assigneeLabel(dispatch: Pick<EventDispatch, 'assignee' | 'status'>): { text: string; muted: boolean } {
  if (dispatch.assignee != null) return { text: dispatch.assignee, muted: false }
  return { text: dispatch.status === 'PENDING' ? '배치 대기' : '—', muted: true }
}

/**
 * 종료 사유 (API 설계서 2.4 EndReason). 새 코드는 원문을 보여 준다
 * TODO(임시 문구, #164): 화면 문구가 화면설계서 4.3에 없다. 팀 확인 후 확정
 */
const END_REASON: Record<string, string> = {
  condition_cleared: '조건 해제',
  track_lost: '추적 끊김',
  schedule_ended: '감시 시간 종료',
  config_changed: '설정 변경',
  engine_stop: '엔진 중지',
  instant: '즉시 종료',
  engine_offline: '엔진 연결 끊김',
}

export function endReasonLabel(code: string | null | undefined): string | null {
  if (code == null) return null
  return END_REASON[code] ?? code
}

/** 관제 판단 카드 상태. unknown은 문서에 없는 review_status */
export type ReviewCardKind = 'waiting' | 'rejected' | 'dispatched' | 'completed' | 'unknown'

export interface ReviewCardState {
  kind: ReviewCardKind
  /** 상태 칩 */
  chip: StatusDisplay
}

/**
 * 관제 판단 상태 (화면설계서 W-03 "관제 판단 상태" 표)
 * - 판단 대기 WAITING / 출동 안 함 REJECTED / 출동 중 DISPATCHED + SENT / 처리 완료 dispatch.status=COMPLETED
 * - DISPATCHED인데 dispatch가 PENDING·PROCESSING이거나 null이면 출동 중 카드에 4.3 문구("배치 대기"·"발송 중")를 쓴다
 *   TODO(임시 규칙, #164): 표에 SENT·COMPLETED만 있다
 */
export function reviewCardState(review: EventReview, dispatch: EventDispatch | null): ReviewCardState {
  switch (review.status) {
    case 'WAITING':
      return { kind: 'waiting', chip: { label: '판단 대기', tone: 'amber' } }
    case 'REJECTED':
      return { kind: 'rejected', chip: { label: '출동 안 함', tone: 'gray' } }
    case 'DISPATCHED': {
      if (dispatch?.status === 'COMPLETED') {
        return { kind: 'completed', chip: { label: '출동 · 처리 완료', tone: 'green' } }
      }
      if (dispatch == null) return { kind: 'dispatched', chip: { label: '출동', tone: 'red' } }
      const step = dispatch.status === 'SENT' ? '발송 완료' : dispatchStatusDisplay(dispatch.status).label
      return { kind: 'dispatched', chip: { label: `출동 · ${step}`, tone: 'red' } }
    }
    default:
      return { kind: 'unknown', chip: { label: String(review.status ?? '—'), tone: 'gray' } }
  }
}

export interface DispatchStep {
  label: string
  /** 그 단계 시각. 없으면 null */
  at: number | null
  done: boolean
}

const AFTER_SENT = ['SENT', 'COMPLETED']

/**
 * 출동 단계 4개: 확정 · 배치 · 발송 · 처리 완료 (화면설계서 W-03 #9)
 * 시각: 확정 review.reviewed_at, 배치 assigned_at, 발송 sent_at, 처리 완료 completed_at
 * 시각이 없어도 상태가 그 단계를 지났으면 완료로 본다
 */
export function dispatchSteps(review: EventReview, dispatch: EventDispatch): DispatchStep[] {
  const status = dispatch.status as string
  const sentOrLater = AFTER_SENT.includes(status)
  return [
    { label: '확정', at: review.reviewed_at, done: true },
    {
      label: '배치',
      at: dispatch.assigned_at,
      done: dispatch.assigned_at != null || dispatch.assignee != null || status === 'PROCESSING' || sentOrLater,
    },
    { label: '발송', at: dispatch.sent_at, done: dispatch.sent_at != null || sentOrLater },
    { label: '처리 완료', at: dispatch.completed_at, done: status === 'COMPLETED' },
  ]
}

/**
 * 인상착의 문구 (화면설계서 W-03 #9, API 설계서 7.2 appearance · 8장)
 * - 이 이벤트의 appearance가 있으면 그 내용
 * - 없고 출동 인상착의 단계가 PENDING이면 "생성 중"
 * TODO(팀 확인, #164): appearance 구조가 문서에 없다(VLM 입출력 명세 v0.8). 문자열이거나 description 문자열이 있을 때만 표시
 * TODO(임시 문구, #164): 인상착의 단계 실패(FAILED·TIMEOUT) 문구는 문서에 없다
 */
export function appearanceText(
  appearance: EventDetail['appearance'],
  appearanceStatus: string | null | undefined,
): { text: string; muted: boolean } {
  const description =
    typeof appearance === 'string'
      ? appearance
      : appearance != null && typeof appearance === 'object' && 'description' in appearance
        ? (appearance as { description: unknown }).description
        : null
  if (typeof description === 'string' && description.trim() !== '') return { text: description, muted: false }
  if (appearanceStatus === 'PENDING') return { text: '생성 중', muted: true }
  if (appearanceStatus === 'FAILED' || appearanceStatus === 'TIMEOUT') {
    return { text: '인상착의를 만들지 못했습니다.', muted: true }
  }
  return { text: '—', muted: true }
}

/** 카메라 영상 모드 (화면설계서 W-03 #6 "카메라(주간·IR)") */
export function cameraModeLabel(isIr: boolean): string {
  return isIr ? 'IR' : '주간'
}
