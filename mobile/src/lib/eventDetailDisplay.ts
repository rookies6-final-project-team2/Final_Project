import type { EventDetail } from '../types/event'
import { NO_SUMMARY } from './dispatchDisplay'

export const NO_SNAPSHOT = '근거 이미지가 없습니다.'

interface Situation {
  summary: string
  /** 구간 판정의 설명. 배회·쓰러짐의 판정이 끝났을 때만 있다 */
  description: string | null
  isEmpty: boolean
}

/** 상황 설명. 구간 판정 결과가 있으면 그것을, 없으면 즉시 판정 요약을 쓴다 (화면설계서 M-02 5번) */
export function situationDisplay({ clip_assessment, quick }: EventDetail): Situation {
  const result = clip_assessment?.last_success
  const summary = result?.summary ?? quick.summary
  const description = result?.description ?? null
  // 요약 없이 설명만 오면 설명을 요약 자리에 보여 준다
  if (summary === null) {
    return { summary: description ?? NO_SUMMARY, description: null, isEmpty: description === null }
  }
  return { summary, description, isEmpty: false }
}

/** 인상착의 (화면설계서 4.3) */
export function appearanceDisplay({ appearance, dispatch }: EventDetail): {
  text: string
  isEmpty: boolean
} {
  if (appearance !== null) return { text: appearance.description, isEmpty: false }
  switch (dispatch.appearance_status) {
    case 'PENDING':
      return { text: '인상착의를 만들고 있습니다.', isEmpty: true }
    case 'FAILED':
    case 'TIMEOUT':
      return { text: '인상착의를 만들지 못했습니다.', isEmpty: true }
    default:
      return { text: '인상착의 정보가 없습니다.', isEmpty: true }
  }
}
