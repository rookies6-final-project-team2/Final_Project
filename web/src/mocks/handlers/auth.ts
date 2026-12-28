import { http, HttpResponse } from 'msw'
import { AUTH_ENABLED } from '../../lib/authConfig.ts'
import type { ApiErrorBody } from '../../types/api.ts'
import type { AuthUser, LoginRequest } from '../../types/auth.ts'
import { mockAccounts } from '../fixtures/auth.ts'

const BASE = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

// A-01~A-04 mock (API 설계서 9장)
// 실제 세션은 HttpOnly 쿠키다. mock은 로그인한 아이디를 localStorage에 두어 새로고침·새 탭에서도 로그인이 이어지는 것을 흉내 낸다
const SESSION_KEY = 'mock-auth-session'
/** 일부러 실패시킬 API 목록. 새로고침한 뒤의 A-03도 실패시킬 수 있게 localStorage에 둔다 */
const FAIL_KEY = 'mock-auth-fail'

type AuthApi = 'login' | 'logout' | 'me' | 'renew'
const AUTH_APIS: readonly AuthApi[] = ['login', 'logout', 'me', 'renew']

function sessionUser(): AuthUser | null {
  const loginId = localStorage.getItem(SESSION_KEY)
  return mockAccounts.find((a) => a.login_id === loginId)?.user ?? null
}

function failingApis(): string[] {
  return (localStorage.getItem(FAIL_KEY) ?? '').split(',').filter(Boolean)
}

function errorResponse(status: number, code: string, message: string) {
  return HttpResponse.json<ApiErrorBody>({ error: { code, message } }, { status })
}

const unauthorized = () => errorResponse(401, 'UNAUTHORIZED', '로그인이 필요합니다.')

/** __mockAuth.fail()로 고른 API면 500, 아니면 null */
function forcedError(api: AuthApi) {
  return failingApis().includes(api)
    ? errorResponse(500, 'INTERNAL_ERROR', '화면 확인용 mock 오류입니다.')
    : null
}

export const authHandlers = [
  // A-01 POST /auth/login
  http.post<never, never, AuthUser | ApiErrorBody>(`${BASE}/auth/login`, async ({ request }) => {
    const forced = forcedError('login')
    if (forced) return forced
    let body: Partial<LoginRequest> | null
    try {
      body = (await request.json()) as Partial<LoginRequest> | null
    } catch {
      body = null
    }
    if (typeof body?.login_id !== 'string' || typeof body.password !== 'string') {
      return errorResponse(400, 'INVALID_PARAMETER', 'login_id와 password가 필요합니다.')
    }
    const { login_id, password } = body
    const account = mockAccounts.find((a) => a.login_id === login_id && a.password === password)
    // TODO(백엔드 확인, #266): 로그인 실패 401의 오류 코드 이름은 문서에 없다. 공통 표(2.3)의 UNAUTHORIZED로 둔다
    if (account == null) {
      return errorResponse(401, 'UNAUTHORIZED', '아이디 또는 비밀번호가 올바르지 않습니다.')
    }
    localStorage.setItem(SESSION_KEY, account.login_id)
    return HttpResponse.json<AuthUser>(account.user)
  }),

  // A-02 POST /auth/logout
  http.post(`${BASE}/auth/logout`, () => {
    const forced = forcedError('logout')
    if (forced) return forced
    if (sessionUser() == null) return unauthorized()
    localStorage.removeItem(SESSION_KEY)
    return new HttpResponse(null, { status: 204 })
  }),

  // A-03 GET /auth/me
  http.get<never, never, AuthUser | ApiErrorBody>(`${BASE}/auth/me`, () => {
    const forced = forcedError('me')
    if (forced) return forced
    const user = sessionUser()
    return user == null ? unauthorized() : HttpResponse.json<AuthUser>(user)
  }),

  // A-04 POST /auth/session/renew. mock 세션은 시간이 지나도 만료되지 않는다. 만료는 __mockAuth.expire()로 만든다
  http.post(`${BASE}/auth/session/renew`, () => {
    const forced = forcedError('renew')
    if (forced) return forced
    return sessionUser() == null ? unauthorized() : new HttpResponse(null, { status: 204 })
  }),

  // 로그인 확인이 켜져 있을 때만: 세션이 없으면 다른 API와 SSE도 401. 세션이 있으면 다음 handler로 넘어간다
  // 역할별 403은 흉내 내지 않는다
  ...(AUTH_ENABLED
    ? [http.all(`${BASE}/*`, () => (sessionUser() == null ? unauthorized() : undefined))]
    : []),
]

/**
 * 화면 확인용 콘솔 함수 (mock 모드에서만 window.__mockAuth)
 * - expire(): 세션을 만료시킨다. 다음 API 요청부터 401 (이미 열린 SSE는 닫지 않는다)
 * - fail(api): 'login' | 'logout' | 'me' | 'renew' 요청을 restore()를 부를 때까지 500으로 실패시킨다
 * - restore(): 실패 설정을 모두 지운다
 * - get(): 지금 로그인한 사용자와 실패 설정
 */
export const mockAuthControls = {
  expire() {
    localStorage.removeItem(SESSION_KEY)
    console.info('[mockAuth] 세션을 만료시켰습니다. 다음 API 요청부터 401입니다.')
  },
  fail(api: AuthApi) {
    if (!AUTH_APIS.includes(api)) return console.warn(`[mockAuth] 없는 이름: ${api} (${AUTH_APIS.join(', ')})`)
    localStorage.setItem(FAIL_KEY, [...new Set([...failingApis(), api])].join(','))
    console.info(`[mockAuth] ${api} 요청을 500으로 실패시킵니다. 되돌리려면 __mockAuth.restore()`)
  },
  restore() {
    localStorage.removeItem(FAIL_KEY)
    console.info('[mockAuth] 실패 설정을 지웠습니다.')
  },
  get() {
    return { user: sessionUser(), failing: failingApis() }
  },
}
