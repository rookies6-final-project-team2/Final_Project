import { http, HttpResponse } from 'msw'
import type { ApiErrorBody } from '../../types/api.ts'
import type {
  DispatchResponse,
  RejectResponse,
  ReviewDecisionRequest,
} from '../../types/dispatch.ts'
import type { EventListItem } from '../../types/event.ts'
import { mockEvents } from '../fixtures/events.ts'

const BASE = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

// D-01·D-02 mock (API 설계서 8장)
// mockEvents의 객체를 직접 바꿔 E-01 목록과 E-02 상세(toEventDetail)가 함께 바뀐다. 페이지를 새로고침하면 처음 값으로 돌아간다

/** mock 관제 요원 이름 (fixtures/eventDetails.ts의 기록자와 같음) */
const MOCK_OPERATOR = 'operator1'

/**
 * 화면 확인용 추가 데이터 (원본 mock 아님): D-02 실패 확인
 * 이 이벤트가 event_ids에 있으면 D-02는 500을 돌려주고 아무것도 저장하지 않는다(전부 미처리)
 * cam1 침입 11-23 23:47:25. cam1 23:47:10~23:47:38 묶음이라 선택하면 3건이 함께 체크된다
 * 오류 코드 이름은 문서에 없다(UPSTREAM_ERROR는 502). 웹은 코드가 아니라 5xx로 판단한다
 */
const REJECT_FAILS_EVENT_ID = 'dc10e4e0-971a-4f3d-8b8f-bdd2aa79792a'

/**
 * 화면 확인용 추가 데이터 (원본 mock 아님): 409 "다른 관제 요원이 이미 처리했습니다." 확인
 * cam1 배회 11-23 23:46:05. D-01·D-02 첫 호출 때 다른 관제 요원이 먼저 출동 확정한 것으로 바꾼 뒤 409를 돌려준다
 */
const ALREADY_HANDLED_EVENT_ID = 'eb966c05-d7e9-4d49-8dae-ce3b95ef70d6'

// 오류 본문 형식: docs/interface/mock/api/error_event_not_found.json (API 설계서 2.3)
function errorResponse(status: number, code: string, message: string) {
  return HttpResponse.json<ApiErrorBody>({ error: { code, message } }, { status })
}

type Resolved = { events: EventListItem[] } | { error: ReturnType<typeof errorResponse> }

/** 요청 본문 검사: event_ids는 1개 이상, 모두 있는 이벤트 */
async function resolveEvents(request: Request): Promise<Resolved> {
  let body: Partial<ReviewDecisionRequest>
  try {
    body = (await request.json()) as Partial<ReviewDecisionRequest>
  } catch {
    return { error: errorResponse(400, 'INVALID_PARAMETER', '요청 본문이 올바르지 않습니다.') }
  }
  const ids = body.event_ids
  if (!Array.isArray(ids) || ids.length === 0 || ids.some((id) => typeof id !== 'string')) {
    return { error: errorResponse(400, 'INVALID_PARAMETER', 'event_ids는 1개 이상이어야 합니다.') }
  }
  const unique = [...new Set(ids)]
  const events = unique.map((id) => mockEvents.find((e) => e.event_id === id))
  if (events.some((e) => e == null)) {
    return { error: errorResponse(404, 'EVENT_NOT_FOUND', '해당 이벤트가 없습니다.') }
  }
  return { events: events as EventListItem[] }
}

/** 화면 확인용: 다른 관제 요원이 먼저 출동 확정한 것처럼 바꾼다 (한 번만) */
function simulateOtherOperator(events: EventListItem[]) {
  const target = events.find((e) => e.event_id === ALREADY_HANDLED_EVENT_ID)
  if (target == null || target.review_status !== 'WAITING') return
  const now = Date.now()
  target.review_status = 'DISPATCHED'
  target.reviewed_at = now
  target.updated_at = now
  target.dispatch_id = crypto.randomUUID()
  target.dispatch_status = 'SENT'
}

function toDispatchResponse(dispatchId: string): DispatchResponse {
  const members = mockEvents.filter((e) => e.dispatch_id === dispatchId)
  const first = members[0]
  return {
    dispatch_id: dispatchId,
    event_ids: members.map((e) => e.event_id),
    status: first?.dispatch_status ?? 'PENDING',
    reviewed_by: MOCK_OPERATOR,
    reviewed_at: first?.reviewed_at ?? null,
    // TODO(mock 임시 값): 응답의 배치·발송 값은 null. E-02 상세는 fixtures/eventDetails.ts가 판단 시각 기준으로 채운다
    assignee: null,
    assigned_at: null,
    sent_at: null,
    completed_at: null,
    appearance_status: null,
  }
}

export const dispatchHandlers = [
  // D-01 POST /dispatches
  http.post<never, never, DispatchResponse | ApiErrorBody>(`${BASE}/dispatches`, async ({ request }) => {
    const resolved = await resolveEvents(request)
    if ('error' in resolved) return resolved.error
    const { events } = resolved

    // 같은 이벤트 목록의 재시도: 모두 같은 출동이고 그 출동의 이벤트가 정확히 이 목록이면 200 기존 출동
    // (화면 확인용 409 이벤트가 재시도로 보이지 않도록 simulateOtherOperator보다 먼저 본다)
    const dispatchIds = new Set(events.map((e) => e.dispatch_id))
    const [onlyId] = dispatchIds
    if (dispatchIds.size === 1 && onlyId != null) {
      const members = mockEvents.filter((e) => e.dispatch_id === onlyId)
      if (members.length === events.length) {
        return HttpResponse.json<DispatchResponse>(toDispatchResponse(onlyId), { status: 200 })
      }
    }

    simulateOtherOperator(events)

    // 이미 다른 출동에 속하거나 판단된 이벤트가 섞이면 아무것도 바꾸지 않는다
    // 출동 안 함 처리된 이벤트가 섞인 경우는 문서에 없어 같은 409로 둔다
    // TODO(팀 확인, #85): 409의 "해당 event_id·dispatch_id"를 오류 본문 어디에 담는지 문서에 없다
    if (events.some((e) => e.review_status !== 'WAITING')) {
      return errorResponse(409, 'ALREADY_DISPATCHED', '이미 다른 출동에 속한 이벤트가 있습니다.')
    }

    const now = Date.now()
    const dispatchId = crypto.randomUUID()
    for (const e of events) {
      e.review_status = 'DISPATCHED'
      e.reviewed_at = now
      e.updated_at = now
      e.dispatch_id = dispatchId
      // TODO(mock 임시 값): 실제는 PENDING → PROCESSING → SENT (API 설계서 8장). mock은 바로 SENT
      e.dispatch_status = 'SENT'
    }
    return HttpResponse.json<DispatchResponse>(toDispatchResponse(dispatchId), { status: 201 })
  }),

  // D-02 POST /events/reject. 전부 처리하거나 전부 처리하지 않는다 (12/10)
  http.post<never, never, RejectResponse | ApiErrorBody>(`${BASE}/events/reject`, async ({ request }) => {
    const resolved = await resolveEvents(request)
    if ('error' in resolved) return resolved.error
    const { events } = resolved

    if (events.some((e) => e.event_id === REJECT_FAILS_EVENT_ID)) {
      return errorResponse(500, 'INTERNAL_ERROR', '화면 확인용 mock 오류입니다.')
    }

    simulateOtherOperator(events)

    // 출동 확정된 이벤트가 섞이면 409, 아무것도 저장하지 않는다
    if (events.some((e) => e.review_status === 'DISPATCHED')) {
      return errorResponse(409, 'ALREADY_REVIEWED', '이미 출동 확정된 이벤트가 있습니다.')
    }

    // 이미 출동 안 함인 이벤트는 기존 값 유지
    const now = Date.now()
    for (const e of events) {
      if (e.review_status === 'REJECTED') continue
      e.review_status = 'REJECTED'
      e.reviewed_at = now
      e.updated_at = now
    }
    return HttpResponse.json<RejectResponse>({
      items: events.map((e) => ({
        event_id: e.event_id,
        review_status: 'REJECTED',
        reviewed_by: MOCK_OPERATOR,
        reviewed_at: e.reviewed_at,
      })),
    })
  }),
]
