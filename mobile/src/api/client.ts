import { mockServer } from '../mocks/server'

/** API 오류. 본문이 {"error":{"code","message"}}(API 설계서 2.3)가 아니면 code는 UNKNOWN */
export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

export interface ApiRequest {
  method: 'GET' | 'POST'
  path: string
  query?: Record<string, string | number | undefined>
  body?: unknown
}

/** 응답 코드와 JSON 본문. 본문이 없는 응답(204)은 body가 undefined */
export interface ApiResponse {
  status: number
  body?: unknown
}

/**
 * 모든 API 요청이 지나는 곳. 성공이면 본문을 돌려주고 실패면 ApiError를 던진다
 * 서버에 연결하지 못하면 fetch처럼 TypeError가 올라간다
 * TODO(서버 연결, #286): 지금은 항상 mock이 답한다. 앱 로그인 방식이 정해지면 실제 서버 요청을 넣는다
 */
export async function request<T>(req: ApiRequest): Promise<T> {
  const { status, body } = await mockServer(req)
  if (status >= 200 && status < 300) return body as T

  const error = (body as { error?: { code?: string; message?: string } } | undefined)?.error
  throw new ApiError(
    status,
    error?.code ?? 'UNKNOWN',
    error?.message ?? `요청에 실패했습니다. (HTTP ${status})`,
  )
}
