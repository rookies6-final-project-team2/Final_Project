import type { ApiErrorBody } from '../types/api.ts'

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

type QueryValue = string | number | boolean | null | undefined
export type QueryParams = Record<string, QueryValue | QueryValue[]>

/** API 오류. 본문이 {"error":{"code","message"}}가 아니면 code는 UNKNOWN */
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

/** 배열 값은 같은 키를 반복한다 (같은 키 반복 = OR, API 설계서 2.3) */
function toSearchParams(params: QueryParams): URLSearchParams {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    const values = Array.isArray(value) ? value : [value]
    for (const v of values) {
      if (v != null) search.append(key, String(v))
    }
  }
  return search
}

/** 응답이 실패면 오류 본문(API 설계서 2.3)을 읽어 ApiError로 던지고, 성공이면 JSON 본문을 돌려준다 */
async function readResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let code = 'UNKNOWN'
    let message = `요청에 실패했습니다. (HTTP ${res.status})`
    try {
      const body = (await res.json()) as Partial<ApiErrorBody>
      if (body.error?.code) code = body.error.code
      if (body.error?.message) message = body.error.message
    } catch {
      // 본문이 JSON이 아니면 기본 문구를 쓴다
    }
    throw new ApiError(res.status, code, message)
  }

  return (await res.json()) as T
}

export async function apiGet<T>(
  path: string,
  params: QueryParams = {},
  signal?: AbortSignal,
): Promise<T> {
  const query = toSearchParams(params).toString()
  const url = `${BASE_URL}${path}${query ? `?${query}` : ''}`
  const res = await fetch(url, {
    headers: { Accept: 'application/json' },
    signal,
  })
  return readResponse<T>(res)
}

/** JSON 본문 POST. 네트워크 오류는 fetch의 TypeError가 그대로 올라간다 */
export async function apiPost<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  return readResponse<T>(res)
}
