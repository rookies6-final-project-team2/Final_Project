// 시각 표시: API는 UTC epoch 밀리초, 화면은 Asia/Seoul (API 설계서 2.2)

/** 한국은 서머타임이 없어 항상 UTC+9다 */
const KST_OFFSET_MS = 9 * 60 * 60 * 1000

/** epoch ms → "MM-DD HH:mm:ss" (KST) */
export function formatKst(ms: number): string {
  return new Date(ms + KST_OFFSET_MS).toISOString().slice(5, 19).replace('T', ' ')
}

/** epoch ms → "HH:mm:ss" (KST) */
export function formatKstTime(ms: number): string {
  return formatKst(ms).slice(6)
}

/** epoch ms → "YYYY-MM-DD" (KST) */
export function kstDate(ms: number): string {
  return new Date(ms + KST_OFFSET_MS).toISOString().slice(0, 10)
}
