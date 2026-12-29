// E-02 → VLM 판정 표시 (화면설계서 W-01 #15, W-03 "VLM 판정 변형" 표, 4.3 상태값 표시 매핑)
// W-01 대시보드, W-03 이벤트 상세, W-05 라벨 검토가 함께 쓴다
import type { EventDetail } from '../types/eventDetail.ts'
import { hasClipAssessment, quickStatusDisplay, type StatusDisplay } from './eventDisplay.ts'

export interface VlmVerdict {
  /** 판정 칩. 같은 문구는 한 번만 */
  chips: StatusDisplay[]
  /** 구간 판정의 출동 권고. 칩이 아니라 빨간 굵은 글자로 쓴다(W-02 원칙) */
  dispatchNeeded: boolean
  /**
   * 요약 위 작은 제목. 배회만 "상황 요약"
   * TODO(팀 확인, #85): 화면설계서 표의 "상황 요약"을 칩이 아니라 요약 제목으로 둠
   */
  summaryTitle: string | null
  /** 요약 문장. muted면 안내 문구(흐리게) */
  summary: { text: string; muted: boolean }
}

const isFailed = (status: string | null | undefined) => status === 'FAILED' || status === 'TIMEOUT'

/**
 * 칩: 즉시 판정 칩 → (배회·쓰러짐) 구간 판정 진행 상태 → 구간 판정 결과(오탐 의심 / 쓰러짐 확인)
 * 요약: 구간 판정 summary → 즉시 판정 summary → 판정 중·실패면 "직접 확인 필요"
 * TODO(팀 확인, #85): 즉시 판정 칩과 구간 판정 진행 중·실패 칩을 함께 표시하는 규칙은 문서에 없음
 */
export function vlmVerdict(
  detail: Pick<EventDetail, 'type' | 'quick' | 'clip_assessment'>,
): VlmVerdict {
  const chips: StatusDisplay[] = []
  const add = (chip: StatusDisplay) => {
    if (!chips.some((c) => c.label === chip.label)) chips.push(chip)
  }

  add(quickStatusDisplay(detail.quick.status))

  const assessment = hasClipAssessment(detail.type) ? detail.clip_assessment : null
  if (assessment?.status === 'PENDING') add(quickStatusDisplay('PENDING'))
  else if (isFailed(assessment?.status)) add(quickStatusDisplay('FAILED'))

  const result = assessment?.last_success ?? null
  if (result?.is_false_positive) add({ label: '오탐 의심', tone: 'amber' })
  else if (result != null && detail.type === 'fall') add({ label: '쓰러짐 확인', tone: 'gray' })

  const inProgressOrFailed =
    detail.quick.status === 'PENDING' ||
    isFailed(detail.quick.status) ||
    assessment?.status === 'PENDING' ||
    isFailed(assessment?.status)

  const text = result?.summary ?? detail.quick.summary
  const summary = text
    ? { text, muted: false }
    : { text: inProgressOrFailed ? '직접 확인 필요' : '—', muted: true }

  return {
    chips,
    dispatchNeeded: result?.dispatch_needed === true,
    summaryTitle: detail.type === 'loitering' ? '상황 요약' : null,
    summary,
  }
}
