import type { AuthUser, LoginRequest } from '../types/auth'
import { request } from './client'

/** A-01 로그인. 아이디나 비밀번호가 다르면 401 */
export function login(body: LoginRequest): Promise<AuthUser> {
  return request({ method: 'POST', path: '/auth/login', body })
}

/** A-02 로그아웃 (204) */
export function logout(): Promise<void> {
  return request({ method: 'POST', path: '/auth/logout' })
}

/** A-03 로그인한 사용자. 로그인하지 않았으면 401 */
export function getMe(): Promise<AuthUser> {
  return request({ method: 'GET', path: '/auth/me' })
}
