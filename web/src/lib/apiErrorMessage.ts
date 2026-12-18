// 404 오류 안내 문구 (API 설계서 2.3 오류 본문 {"error":{"code","message"}})
// 같은 404라도 code로 나눈다
// - EVENT_NOT_FOUND 등: 대상 이벤트가 없음
// - NOT_FOUND: 경로가 없음(백엔드가 아직 구현하지 않은 API)
// 405 METHOD_NOT_ALLOWED도 미구현으로 본다: 아직 없는 POST /events/reject(D-02)가
// 이미 있는 GET /events/{event_id}와 경로가 겹쳐 404 대신 405로 온다
import { ApiError } from '../api/client.ts'

/** TODO(임시 문구, #134): 백엔드 미구현 API 안내는 화면설계서에 없다 */
export const UNSUPPORTED_MESSAGE = '아직 지원되지 않는 기능입니다.'
export const EVENT_NOT_FOUND_MESSAGE = '해당 이벤트가 없습니다.'

/** 백엔드에 아직 없는 API인지 (404 NOT_FOUND, 405 METHOD_NOT_ALLOWED) */
export function isUnsupportedApi(error: unknown): boolean {
  if (!(error instanceof ApiError)) return false
  return (
    (error.status === 404 && error.code === 'NOT_FOUND') ||
    (error.status === 405 && error.code === 'METHOD_NOT_ALLOWED')
  )
}

/** 400 INVALID_PARAMETER인지 (E-02는 event_id가 UUID 형식이 아니면 400, API 설계서 7.2) */
export function isInvalidParameter(error: unknown): boolean {
  return error instanceof ApiError && error.status === 400 && error.code === 'INVALID_PARAMETER'
}

/** 404면 안내 문구, 404가 아니면 null (다시 시도할 수 있는 오류) */
export function notFoundMessage(error: unknown): string | null {
  if (!(error instanceof ApiError) || error.status !== 404) return null
  return isUnsupportedApi(error) ? UNSUPPORTED_MESSAGE : EVENT_NOT_FOUND_MESSAGE
}
