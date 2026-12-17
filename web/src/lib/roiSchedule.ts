// W-04 규칙 시간대 (화면설계서 W-04 #7 "요일·시간대", 이벤트 판정 정의서 3.2·6.0)
// - schedule=null이면 항상 판정
// - 창(windows)은 여러 개일 수 있지만 화면은 1개만 편집한다. 2개 이상이면 읽기 전용으로 두고 그대로 보낸다
//   TODO(임시 규칙, #185): 시간대 창을 여러 개 편집하는 화면은 문서·Figma에 없다
// - end가 start보다 이르면 다음 날까지. 자정을 넘는 구간은 시작한 날 요일 기준(판정 정의서 6.0)
import type { RoiSchedule } from '../types/roi.ts'
import { SCHEDULE_TZ } from './roiRules.ts'

/** 1=월 ~ 7=일 */
export const WEEKDAYS: readonly { day: number; label: string }[] = [
  { day: 1, label: '월' },
  { day: 2, label: '화' },
  { day: 3, label: '수' },
  { day: 4, label: '목' },
  { day: 5, label: '금' },
  { day: 6, label: '토' },
  { day: 7, label: '일' },
]

const ALL_DAYS = [1, 2, 3, 4, 5, 6, 7]
const TIME_PATTERN = /^([01]\d|2[0-3]):[0-5]\d$/

/** 화면 편집 값 */
export interface ScheduleDraft {
  /** 항상 판정(schedule=null) */
  always: boolean
  days: number[]
  start: string
  end: string
  /** 창이 2개 이상이라 화면에서 고칠 수 없는 원래 값. null이면 편집 가능 */
  locked: RoiSchedule | null
}

/** 항상 판정을 끌 때 보여 줄 처음 값(판정 정의서 6.1 예시 매일 22:00~07:00) */
const DEFAULT_WINDOW = { days: ALL_DAYS, start: '22:00', end: '07:00' }

export function scheduleToDraft(schedule: RoiSchedule | null | undefined): ScheduleDraft {
  if (schedule == null || schedule.windows.length === 0) {
    return { always: true, ...DEFAULT_WINDOW, days: [...DEFAULT_WINDOW.days], locked: null }
  }
  if (schedule.windows.length > 1) {
    return { always: false, ...DEFAULT_WINDOW, days: [...DEFAULT_WINDOW.days], locked: schedule }
  }
  const [window] = schedule.windows
  return { always: false, days: [...window.days], start: window.start, end: window.end, locked: null }
}

export function draftToSchedule(draft: ScheduleDraft): RoiSchedule | null {
  if (draft.locked != null) return draft.locked
  if (draft.always) return null
  return {
    tz: SCHEDULE_TZ,
    windows: [{ days: [...draft.days].sort((a, b) => a - b), start: draft.start, end: draft.end }],
  }
}

/** 끝 시각이 시작 시각보다 이르면 다음 날까지 */
export function isOvernight(start: string, end: string): boolean {
  return TIME_PATTERN.test(start) && TIME_PATTERN.test(end) && end < start
}

/**
 * 시간대 입력 오류 문구. 문제가 없으면 null
 * TODO(임시 문구, #185): 시간대 입력 오류 문구는 화면설계서에 없다
 */
export function validateSchedule(draft: ScheduleDraft): string | null {
  if (draft.locked != null || draft.always) return null
  if (draft.days.length === 0) return '요일을 하나 이상 선택하십시오.'
  if (!TIME_PATTERN.test(draft.start) || !TIME_PATTERN.test(draft.end)) return '시각을 HH:MM 형식으로 입력하십시오.'
  if (draft.start === draft.end) return '시작 시각과 끝 시각이 같습니다.'
  return null
}

function daysLabel(days: readonly number[]): string {
  const sorted = [...new Set(days)].sort((a, b) => a - b)
  const key = sorted.join(',')
  if (key === '1,2,3,4,5,6,7') return '매일'
  if (key === '1,2,3,4,5') return '평일'
  if (key === '6,7') return '주말'
  return sorted.map((day) => WEEKDAYS.find((w) => w.day === day)?.label ?? String(day)).join('·')
}

/** 접힌 ROI 카드의 시간대 요약. 예: "항상", "매일 22:00~07:00(다음 날)" (Figma 디자인 v0.3 "· 항상") */
export function scheduleSummary(schedule: RoiSchedule | null | undefined): string {
  if (schedule == null || schedule.windows.length === 0) return '항상'
  return schedule.windows
    .map((w) => `${daysLabel(w.days)} ${w.start}~${w.end}${isOvernight(w.start, w.end) ? '(다음 날)' : ''}`)
    .join(' / ')
}
