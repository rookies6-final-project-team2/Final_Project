// 인증 타입 (API 설계서 2.4 Role, 9장 A-01~A-03)

/** OPERATOR 관제 요원, RESPONDER 출동 요원. 이 앱은 RESPONDER만 쓸 수 있다 */
export type Role = 'OPERATOR' | 'RESPONDER'

/** A-01 POST /auth/login 요청 */
export interface LoginRequest {
  login_id: string
  password: string
}

/** A-01·A-03 응답 */
export interface AuthUser {
  user_id: string
  name: string
  role: Role
}
