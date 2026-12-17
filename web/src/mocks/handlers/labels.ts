import { http, HttpResponse } from 'msw'
import type { ApiErrorBody } from '../../types/api.ts'
import type { FalsePositiveType, LabelPutRequest, LabelPutResponse } from '../../types/label.ts'
import { mockEvents } from '../fixtures/events.ts'
import { storedLabelDetails } from '../fixtures/labels.ts'

const BASE = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

// L-01 PUT·DELETE /events/{event_id}/label mock (API 설계서 7.5)
// 라벨 값은 mockEvents의 operator_label을 직접 바꿔 E-01(label=none 필터)과 E-02 상세가 함께 바뀐다
// 오탐 종류·메모 등은 fixtures/labels.ts에 둔다. 페이지를 새로고침하면 처음 값으로 돌아간다
// 실제 백엔드는 저장 뒤 S-01 event.updated를 보내지만 mock SSE는 고정 시나리오라 보내지 않는다. 화면은 저장 응답 뒤 직접 다시 불러온다

/** mock 관제 요원 이름 (fixtures/eventDetails.ts의 기록자와 같음) */
const MOCK_OPERATOR = 'operator1'

/**
 * 화면 확인용 추가 데이터 (원본 mock 아님): L-01 저장 실패 확인
 * cam2 침입 11-23 23:42:00 (라벨 미입력). 이 이벤트의 PUT은 500을 돌려주고 아무것도 저장하지 않는다
 */
export const LABEL_SAVE_FAILS_EVENT_ID = '9191f183-ff04-4bc8-baaf-cc105801279e'

const LABELS = ['PERSON', 'FALSE_POSITIVE']
const FALSE_POSITIVE_TYPES: FalsePositiveType[] = [
  'mannequin',
  'image_screen',
  'reflection_shadow',
  'object',
  'animal',
  'other',
]

// 오류 본문 형식: docs/interface/mock/api/error_event_not_found.json (API 설계서 2.3)
function errorResponse(status: number, code: string, message: string) {
  return HttpResponse.json<ApiErrorBody>({ error: { code, message } }, { status })
}

const invalidParameter = (message: string) => errorResponse(400, 'INVALID_PARAMETER', message)
const eventNotFound = () => errorResponse(404, 'EVENT_NOT_FOUND', '해당 이벤트가 없습니다.')

const findEvent = (eventId: string) => mockEvents.find((e) => e.event_id === eventId)

/** 요청 본문 검사. 문제가 있으면 400 응답, 없으면 정리한 요청 */
function validate(body: Partial<LabelPutRequest> | null): LabelPutRequest | ReturnType<typeof invalidParameter> {
  if (body == null || typeof body !== 'object') return invalidParameter('요청 본문이 올바르지 않습니다.')
  const { label, false_positive_type: type, memo } = body
  if (typeof label !== 'string' || !LABELS.includes(label)) {
    return invalidParameter('label 값이 올바르지 않습니다.')
  }
  if (type != null && !FALSE_POSITIVE_TYPES.includes(type)) {
    return invalidParameter('false_positive_type 값이 올바르지 않습니다.')
  }
  if (label === 'FALSE_POSITIVE' && type == null) {
    return invalidParameter('오탐이면 false_positive_type이 필요합니다.')
  }
  if (memo != null && typeof memo !== 'string') return invalidParameter('memo 값이 올바르지 않습니다.')
  return {
    label,
    // 문서는 사람일 때 오탐 종류를 어떻게 다룰지 정하지 않았다. mock은 버린다
    false_positive_type: label === 'FALSE_POSITIVE' ? (type ?? null) : null,
    memo: memo ?? null,
  }
}

export const labelHandlers = [
  // L-01 PUT. 같은 이벤트에 다시 보내면 덮어쓴다
  http.put<{ eventId: string }, Partial<LabelPutRequest>, LabelPutResponse | ApiErrorBody>(
    `${BASE}/events/:eventId/label`,
    async ({ request, params }) => {
      const event = findEvent(params.eventId)
      if (event == null) return eventNotFound()
      if (params.eventId === LABEL_SAVE_FAILS_EVENT_ID) {
        return errorResponse(500, 'INTERNAL_ERROR', '화면 확인용 mock 오류입니다.')
      }

      let body: Partial<LabelPutRequest> | null
      try {
        body = (await request.json()) as Partial<LabelPutRequest> | null
      } catch {
        body = null
      }
      const checked = validate(body)
      if (checked instanceof Response) return checked

      const now = Date.now()
      event.operator_label = checked.label
      event.updated_at = now
      storedLabelDetails.set(event.event_id, {
        false_positive_type: checked.false_positive_type,
        memo: checked.memo,
        labeled_by: MOCK_OPERATOR,
        labeled_at: now,
      })
      return HttpResponse.json<LabelPutResponse>({
        event_id: event.event_id,
        label: checked.label,
        false_positive_type: checked.false_positive_type,
        memo: checked.memo,
        labeled_by: MOCK_OPERATOR,
        labeled_at: now,
      })
    },
  ),

  // L-01 DELETE. 라벨을 지우고 204
  http.delete<{ eventId: string }>(`${BASE}/events/:eventId/label`, ({ params }) => {
    const event = findEvent(params.eventId)
    if (event == null) return eventNotFound()
    event.operator_label = null
    event.updated_at = Date.now()
    storedLabelDetails.delete(event.event_id)
    return new HttpResponse(null, { status: 204 })
  }),
]
