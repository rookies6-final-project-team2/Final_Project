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

export interface RequestOptions {
  /** true면 401을 부른 쪽에서 처리한다. 세션 만료로 알리지 않는다 (A-01~A-03) */
  handlesUnauthorized?: boolean
}

type UnauthorizedListener = () => void
const unauthorizedListeners = new Set<UnauthorizedListener>()

/**
 * API가 401을 돌려주면 부른다 (세션 만료, 화면설계서 3.6). 돌려받은 함수를 부르면 그만 듣는다
 * 동시에 보낸 요청이 모두 401이면 여러 번 불린다. 401 오류(ApiError)는 그대로 부른 쪽에도 올라간다
 */
export function onUnauthorized(listener: UnauthorizedListener): () => void {
  unauthorizedListeners.add(listener)
  return () => {
    unauthorizedListeners.delete(listener)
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

/** 실패 응답의 오류 본문(API 설계서 2.3)을 읽어 ApiError로 만든다 */
async function toApiError(res: Response, options: RequestOptions = {}): Promise<ApiError> {
  if (res.status === 401 && !options.handlesUnauthorized) {
    unauthorizedListeners.forEach((listener) => listener())
  }
  let code = 'UNKNOWN'
  let message = `요청에 실패했습니다. (HTTP ${res.status})`
  try {
    const body = (await res.json()) as Partial<ApiErrorBody>
    if (body.error?.code) code = body.error.code
    if (body.error?.message) message = body.error.message
  } catch {
    // 본문이 JSON이 아니면 기본 문구를 쓴다
  }
  return new ApiError(res.status, code, message)
}

/** 응답이 실패면 오류 본문(API 설계서 2.3)을 읽어 ApiError로 던지고, 성공이면 JSON 본문을 돌려준다 */
async function readResponse<T>(res: Response, options?: RequestOptions): Promise<T> {
  if (!res.ok) throw await toApiError(res, options)
  return (await res.json()) as T
}

/**
 * 주소를 첫 1바이트만 요청해 실패 이유를 읽는다. 성공(200·206)이면 null, 실패면 ApiError
 * <video>는 응답 코드를 알려 주지 않아, 재생이 실패한 뒤 같은 주소의 오류 코드를 확인할 때 쓴다
 * 네트워크·CORS 오류는 fetch의 TypeError가 그대로 올라간다
 */
export async function probeError(url: string, signal?: AbortSignal): Promise<ApiError | null> {
  const res = await fetch(url, { headers: { Range: 'bytes=0-0' }, signal })
  if (res.ok) {
    // 본문은 쓰지 않는다
    void res.body?.cancel()
    return null
  }
  return toApiError(res)
}

export async function apiGet<T>(
  path: string,
  params: QueryParams = {},
  signal?: AbortSignal,
  options?: RequestOptions,
): Promise<T> {
  const query = toSearchParams(params).toString()
  const url = `${BASE_URL}${path}${query ? `?${query}` : ''}`
  const res = await fetch(url, {
    headers: { Accept: 'application/json' },
    signal,
  })
  return readResponse<T>(res, options)
}

/** JSON 본문 요청. 네트워크 오류는 fetch의 TypeError가 그대로 올라간다 */
async function apiSend<T>(
  method: 'POST' | 'PUT',
  path: string,
  body: unknown,
  signal?: AbortSignal,
  options?: RequestOptions,
): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method,
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  return readResponse<T>(res, options)
}

/** JSON 본문 POST. 네트워크 오류는 fetch의 TypeError가 그대로 올라간다 */
export function apiPost<T>(
  path: string,
  body: unknown,
  signal?: AbortSignal,
  options?: RequestOptions,
): Promise<T> {
  return apiSend<T>('POST', path, body, signal, options)
}

/** 본문 없이 보내고 응답 본문도 읽지 않는 POST (204). 네트워크 오류는 fetch의 TypeError가 그대로 올라간다 */
export async function apiPostNoContent(path: string, options?: RequestOptions): Promise<void> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method: 'POST',
    headers: { Accept: 'application/json' },
  })
  if (!res.ok) throw await toApiError(res, options)
}

/** JSON 본문 PUT. 네트워크 오류는 fetch의 TypeError가 그대로 올라간다 */
export function apiPut<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return apiSend<T>('PUT', path, body, signal)
}
