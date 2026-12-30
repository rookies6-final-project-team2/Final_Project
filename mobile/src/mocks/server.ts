import type { ApiRequest, ApiResponse } from '../api/client'
import type { LoginRequest } from '../types/auth'
import type { DispatchPage } from '../types/dispatch'
import { MOCK_PASSWORD, mockAccounts } from './accounts'
import { mockDispatches } from './dispatches'

/** 불러오는 중 화면이 잠깐 보이도록 응답을 늦춘다 */
const DELAY_MS = 400

/** unstable 계정에서 로그인한 뒤 목록 조회가 실패하는 시간. 지나면 [다시 시도]가 성공한다 */
const UNSTABLE_MS = 15_000

/** API 설계서에 D-03 기본 개수가 없어 E-01과 같은 값을 쓴다 */
const DEFAULT_SIZE = 20

let session: { account: (typeof mockAccounts)[number]; loggedInAt: number } | null = null

/** 백엔드 없이 화면을 확인하기 위한 mock. 경로와 응답은 API 설계서를 따른다 */
export async function mockServer(req: ApiRequest): Promise<ApiResponse> {
  await new Promise((resolve) => setTimeout(resolve, DELAY_MS))

  switch (`${req.method} ${req.path}`) {
    case 'POST /auth/login':
      return login(req.body as LoginRequest)
    case 'POST /auth/logout':
      session = null
      return { status: 204 }
    case 'GET /auth/me':
      return session ? { status: 200, body: session.account.user } : unauthorized()
    case 'GET /dispatches':
      return listDispatches(req.query ?? {})
    default:
      return error(404, 'NOT_FOUND', `mock에 없는 경로입니다. (${req.method} ${req.path})`)
  }
}

function login({ login_id, password }: LoginRequest): ApiResponse {
  const account = mockAccounts.find(({ loginId }) => loginId === login_id)
  if (!account || password !== MOCK_PASSWORD) return unauthorized()
  session = { account, loggedInAt: Date.now() }
  return { status: 200, body: account.user }
}

/** D-03. 커서는 다음에 줄 항목의 순서다. 화면은 뜻을 모르는 문자열로 다룬다 */
function listDispatches({ status, cursor, size }: NonNullable<ApiRequest['query']>): ApiResponse {
  if (!session) return unauthorized()
  const { account, loggedInAt } = session
  if (account.user.role !== 'RESPONDER') return error(403, 'FORBIDDEN', '권한이 없습니다.')
  if (account.scenario === 'unstable' && Date.now() - loggedInAt < UNSTABLE_MS) {
    return error(500, 'INTERNAL_ERROR', '서버 오류가 발생했습니다.')
  }

  const matched = mockDispatches[account.scenario].filter(
    (dispatch) => status === undefined || dispatch.status === status,
  )
  const start = Number(cursor ?? 0)
  const end = start + Number(size ?? DEFAULT_SIZE)
  const page: DispatchPage = {
    items: matched.slice(start, end),
    next_cursor: end < matched.length ? String(end) : null,
  }
  return { status: 200, body: page }
}

function unauthorized(): ApiResponse {
  return error(401, 'UNAUTHORIZED', '인증이 필요합니다.')
}

function error(status: number, code: string, message: string): ApiResponse {
  return { status, body: { error: { code, message } } }
}
