// 시각 표시: API는 UTC epoch 밀리초, 화면은 Asia/Seoul (API 설계서 2.2)
const kstFormatter = new Intl.DateTimeFormat('ko-KR', {
  timeZone: 'Asia/Seoul',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23',
})

const DAY_MS = 24 * 60 * 60 * 1000
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/

/** "YYYY-MM-DD" 형식이고 실제 있는 날짜인지 (2026-02-30처럼 넘치는 날짜는 거른다) */
export function isDateString(value: string | null | undefined): value is string {
  if (value == null || !DATE_RE.test(value)) return false
  const ms = kstDayStartMs(value)
  return Number.isFinite(ms) && todayKst(ms) === value
}

/** KST 날짜("YYYY-MM-DD")의 00:00:00.000 → epoch ms */
export function kstDayStartMs(date: string): number {
  return Date.parse(`${date}T00:00:00+09:00`)
}

/** KST 날짜("YYYY-MM-DD")의 23:59:59.999 → epoch ms */
export function kstDayEndMs(date: string): number {
  return kstDayStartMs(date) + DAY_MS - 1
}

const kstDateFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Seoul',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

/** 오늘 KST 날짜 "YYYY-MM-DD" */
export function todayKst(now: number = Date.now()): string {
  return kstDateFormatter.format(new Date(now))
}

/** KST 날짜에 n일을 더한 날짜 "YYYY-MM-DD" (음수면 뺌) */
export function addDaysKst(date: string, days: number): string {
  return todayKst(kstDayStartMs(date) + days * DAY_MS)
}

/** epoch ms → "HH:mm:ss" (KST). 값이 없으면 "—". 대시보드 타일의 마지막 프레임 시각 */
export function formatKstTime(ms: number | null | undefined): string {
  const full = formatKst(ms)
  return full === '—' ? full : full.slice(6)
}

/**
 * 체류 시간 표기. 60초 미만 "16.4초", 1시간 미만 "1분 5초", 그 이상 "2시간 3분"
 * TODO(임시 규칙, #85): 표기 형식은 문서에 없다. 팀 확인 후 확정
 */
export function formatDwell(ms: number): string {
  const safe = Math.max(0, ms)
  if (safe < 60_000) return `${(Math.floor(safe / 100) / 10).toFixed(1)}초`
  const totalSec = Math.floor(safe / 1000)
  if (safe < 3_600_000) return `${Math.floor(totalSec / 60)}분 ${totalSec % 60}초`
  const totalMin = Math.floor(totalSec / 60)
  return `${Math.floor(totalMin / 60)}시간 ${totalMin % 60}분`
}

/** epoch ms → "MM-DD HH:mm:ss" (KST). 값이 없으면 "—" */
export function formatKst(ms: number | null | undefined): string {
  if (ms == null || !Number.isFinite(ms)) return '—'
  const parts = kstFormatter.formatToParts(new Date(ms))
  const get = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((p) => p.type === type)?.value ?? '00'
  return `${get('month')}-${get('day')} ${get('hour')}:${get('minute')}:${get('second')}`
}

const kstYearFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Seoul',
  year: 'numeric',
})

/** epoch ms → "YYYY-MM-DD HH:mm:ss" (KST). 값이 없으면 "—". W-03 제목의 발생 일시 */
export function formatKstDateTime(ms: number | null | undefined): string {
  const full = formatKst(ms)
  if (full === '—' || ms == null) return full
  return `${kstYearFormatter.format(new Date(ms))}-${full}`
}
