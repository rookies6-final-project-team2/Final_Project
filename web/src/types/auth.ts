// 인증 타입 (API 설계서 2.4 Role, 9장 A-01~A-04)

/** OPERATOR 관제 요원, RESPONDER 출동 요원. 문서에 없는 값이 올 수 있어 화면에서는 기본값을 둔다 */
export type Role = 'OPERATOR' | 'RESPONDER'

/** A-01 POST /auth/login 요청 */
export interface LoginRequest {
  login_id: string
  password: string
}

/** A-01·A-03 응답. 세션은 HttpOnly 쿠키로 오므로 본문에 없다 */
export interface AuthUser {
  user_id: string
  name: string
  role: Role
}
