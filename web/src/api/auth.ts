import type { AuthUser, LoginRequest } from '../types/auth.ts'
import { apiGet, apiPost, apiPostNoContent } from './client.ts'

// 인증 API (API 설계서 9장). 세션은 HttpOnly 쿠키라 코드에서 읽거나 저장하지 않는다. 같은 출처 요청에는 브라우저가 쿠키를 붙인다
// A-01~A-03의 401은 세션 만료가 아닌 뜻도 있어(비밀번호 오류, 로그인 전, 이미 끝난 세션) 부른 쪽에서 처리한다

/** A-01 POST /auth/login. 아이디나 비밀번호가 다르면 401 */
export function login(body: LoginRequest) {
  return apiPost<AuthUser>('/auth/login', body, undefined, { handlesUnauthorized: true })
}

/** A-02 POST /auth/logout. 성공 204 */
export function logout() {
  return apiPostNoContent('/auth/logout', { handlesUnauthorized: true })
}

/** A-03 GET /auth/me. 로그인하지 않았으면 401 */
export function fetchMe(signal?: AbortSignal) {
  return apiGet<AuthUser>('/auth/me', {}, signal, { handlesUnauthorized: true })
}

/** A-03을 로그인한 뒤에 다시 부른다. 이때의 401은 세션이 끝난 것이므로 만료로 알린다 */
export function recheckMe() {
  return apiGet<AuthUser>('/auth/me')
}

/**
 * A-04 POST /auth/session/renew. 성공 204, 만료·폐기된 세션은 401
 * TODO(백엔드 확인, #266): 경로와 응답 코드는 API 설계서 9장에 "협의용 제안"으로 적혀 있다
 */
export function renewSession() {
  return apiPostNoContent('/auth/session/renew')
}
