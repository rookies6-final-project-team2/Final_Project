import { http, HttpResponse } from 'msw'
import type { ApiErrorBody } from '../../types/api.ts'
import type { EventListItem, EventListResponse } from '../../types/event.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import type { EventDetections } from '../../types/eventDetections.ts'
import { DETAIL_SERVER_ERROR_EVENT_ID } from '../fixtures/detailScenarios.ts'
import { toEventDetail } from '../fixtures/eventDetails.ts'
import { toEventDetections } from '../fixtures/eventDetections.ts'
import { bulkUnlabeledEvents, isBulkEvent, mockEvents } from '../fixtures/events.ts'

const BASE = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

const REVIEW_STATUSES = ['WAITING', 'REJECTED', 'DISPATCHED']
const PRIORITIES = ['NORMAL', 'LOW']
const SORTS = ['desc', 'asc', 'priority']
const LABELS = ['PERSON', 'FALSE_POSITIVE', 'none']
const TYPES = ['intrusion', 'loitering', 'leaving', 'fall']
const STATES = ['open', 'closed']

// 오류 본문 형식: docs/interface/mock/api/error_event_not_found.json (API 설계서 2.3)
function invalidParameter(message: string) {
  return HttpResponse.json<ApiErrorBody>(
    { error: { code: 'INVALID_PARAMETER', message } },
    { status: 400 },
  )
}

function errorResponse(status: number, code: string, message: string) {
  return HttpResponse.json<ApiErrorBody>({ error: { code, message } }, { status })
}

/** E-02는 event_id가 UUID 형식이 아니면 400 (API 설계서 7.2, 백엔드 PR #170) */
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

const eventNotFound = () => errorResponse(404, 'EVENT_NOT_FOUND', '해당 이벤트가 없습니다.')

/** 목록 mock에서 E-02 상세를 만든다. 없으면 null */
function findDetail(eventId: string): EventDetail | null {
  const item = mockEvents.find((e) => e.event_id === eventId)
  return item == null ? null : toEventDetail(item)
}

/**
 * E-04 녹화 상태별 오류 (API 설계서 2.3·7.4). 문구는 백엔드 W-03 개발용 조회 서버와 같다
 * ready는 MSW에 영상 파일이 없어 502로 끝낸다(화면 확인용). 실제 재생은 백엔드 조회 서버로 확인한다
 */
const CLIP_ERRORS: Record<string, [number, string, string]> = {
  recording: [409, 'CLIP_RECORDING', '녹화를 반영하는 중입니다.'],
  expired: [404, 'CLIP_EXPIRED', '보관 기간이 지났습니다.'],
  unavailable: [404, 'CLIP_UNAVAILABLE', '이 구간의 녹화가 없습니다.'],
}

// 커서는 불투명 문자열 (API 설계서 2.3). mock은 base64로 감싼다
// - 발생 시각 정렬(desc·asc): 마지막 항목의 started_at·event_id. 그 사이 목록에서 빠지거나 더해진 이벤트가 있어도
//   다음 페이지가 밀리지 않는다(W-05에서 저장한 뒤 [더 불러오기]해도 건너뛰는 항목이 없음)
// - 그 밖의 정렬(priority, updated_since): 몇 번째부터인지(offset)
type Cursor = { offset: number } | { startedAt: number; eventId: string }
const encodeOffsetCursor = (offset: number) => btoa(`offset:${offset}`)
const encodeKeyCursor = (e: EventListItem) => btoa(`key:${e.started_at}:${e.event_id}`)
function decodeCursor(cursor: string): Cursor | null {
  try {
    const raw = atob(cursor)
    const offset = /^offset:(\d+)$/.exec(raw)
    if (offset) return { offset: Number(offset[1]) }
    const key = /^key:(\d+):(.+)$/.exec(raw)
    if (key) return { startedAt: Number(key[1]), eventId: key[2] }
    return null
  } catch {
    return null
  }
}

/** 발생 시각 정렬에서 e가 커서 항목보다 뒤인지 (compareStarted와 같은 순서) */
function isAfterKey(e: EventListItem, key: { startedAt: number; eventId: string }, dir: 1 | -1) {
  if (e.started_at !== key.startedAt) return (e.started_at - key.startedAt) * dir > 0
  return dir === 1 ? e.event_id > key.eventId : e.event_id < key.eventId
}

// 같은 밀리초에서도 순서가 유지되도록 event_id를 함께 쓴다 (API 설계서 7.1)
function compareStarted(a: EventListItem, b: EventListItem, dir: 1 | -1) {
  if (a.started_at !== b.started_at) return (a.started_at - b.started_at) * dir
  return a.event_id < b.event_id ? -dir : a.event_id > b.event_id ? dir : 0
}

// E-01 GET /events
// camera_id·type·review_status·label은 반복하면 OR, 다른 키끼리는 AND (API 설계서 2.3)
// from·to(started_at 범위, 둘 다 포함), updated_since, state, priority, sort, size, cursor, include_total
export const eventHandlers = [
  http.get(`${BASE}/events`, ({ request }) => {
    const params = new URL(request.url).searchParams

    const parseMs = (key: string): number | null | 'invalid' => {
      const raw = params.get(key)
      if (raw == null) return null
      const n = Number(raw)
      return raw !== '' && Number.isInteger(n) ? n : 'invalid'
    }
    const from = parseMs('from')
    const to = parseMs('to')
    if (from === 'invalid' || to === 'invalid') {
      return invalidParameter('from·to는 epoch 밀리초 정수여야 합니다.')
    }
    // updated_since: 이 시각 이상으로 변경된 이벤트. 값이 있으면 updated_at, event_id 오름차순 (API 설계서 7.1 재동기화)
    const updatedSince = parseMs('updated_since')
    if (updatedSince === 'invalid') {
      return invalidParameter('updated_since는 epoch 밀리초 정수여야 합니다.')
    }
    if (from != null && to != null && from > to) {
      return invalidParameter('from은 to보다 클 수 없습니다.')
    }

    const cameraIds = params.getAll('camera_id')

    const types = params.getAll('type')
    if (types.some((v) => !TYPES.includes(v))) {
      return invalidParameter('type 값이 올바르지 않습니다.')
    }

    // state: open은 ended_at=null, closed는 종료된 이벤트 (API 설계서 7.1)
    const state = params.get('state')
    if (state != null && !STATES.includes(state)) {
      return invalidParameter('state 값이 올바르지 않습니다.')
    }

    const reviewStatuses = params.getAll('review_status')
    if (reviewStatuses.some((v) => !REVIEW_STATUSES.includes(v))) {
      return invalidParameter('review_status 값이 올바르지 않습니다.')
    }

    const priority = params.get('priority')
    if (priority != null && !PRIORITIES.includes(priority)) {
      return invalidParameter('priority 값이 올바르지 않습니다.')
    }

    // label: 반복하면 OR, none은 미입력(null), 생략하면 라벨로 제한하지 않음 (API 설계서 7.1)
    const labels = params.getAll('label')
    if (labels.some((v) => !LABELS.includes(v))) {
      return invalidParameter('label 값이 올바르지 않습니다.')
    }

    const sort = params.get('sort') ?? 'desc'
    if (!SORTS.includes(sort)) {
      return invalidParameter('sort 값이 올바르지 않습니다.')
    }

    const sizeParam = params.get('size')
    const size = sizeParam == null ? 20 : Number(sizeParam)
    if (!Number.isInteger(size) || size < 1 || size > 100) {
      return invalidParameter('size는 1~100 사이의 정수여야 합니다.')
    }

    const cursorParam = params.get('cursor')
    const cursor = cursorParam == null ? null : decodeCursor(cursorParam)
    if (cursorParam != null && cursor == null) {
      return invalidParameter('cursor 값이 올바르지 않습니다.')
    }
    // 발생 시각 정렬이면 started_at·event_id 커서를 쓴다
    const keyDir: 1 | -1 | null =
      updatedSince != null || sort === 'priority' ? null : sort === 'asc' ? 1 : -1

    // 필터 → 정렬 → 커서로 나누기 (API 설계서 2.3)
    const filtered = mockEvents.filter(
      (e) =>
        (from == null || e.started_at >= from) &&
        (to == null || e.started_at <= to) &&
        (updatedSince == null || e.updated_at >= updatedSince) &&
        (cameraIds.length === 0 || cameraIds.includes(e.camera_id)) &&
        (types.length === 0 || types.includes(e.type)) &&
        (state == null || (state === 'open') === (e.ended_at == null)) &&
        (reviewStatuses.length === 0 ||
          reviewStatuses.includes(e.review_status)) &&
        (priority == null || e.priority === priority) &&
        (labels.length === 0 || labels.includes(e.operator_label ?? 'none')),
    )

    const sorted = [...filtered].sort((a, b) => {
      if (updatedSince != null) {
        if (a.updated_at !== b.updated_at) return a.updated_at - b.updated_at
        return a.event_id < b.event_id ? -1 : a.event_id > b.event_id ? 1 : 0
      }
      if (sort === 'asc') return compareStarted(a, b, 1)
      if (sort === 'priority' && a.priority !== b.priority) {
        return a.priority === 'NORMAL' ? -1 : 1
      }
      return compareStarted(a, b, -1)
    })

    let start = 0
    if (cursor != null && 'offset' in cursor) start = cursor.offset
    else if (cursor != null) {
      if (keyDir == null) return invalidParameter('cursor 값이 올바르지 않습니다.')
      const index = sorted.findIndex((e) => isAfterKey(e, cursor, keyDir))
      start = index === -1 ? sorted.length : index
    }
    const items = sorted.slice(start, start + size)
    const hasNext = start + size < sorted.length
    const body: EventListResponse = {
      items,
      next_cursor: !hasNext
        ? null
        : keyDir != null
          ? encodeKeyCursor(items[items.length - 1])
          : encodeOffsetCursor(start + size),
    }
    if (params.get('include_total') === 'true') {
      body.total_count = sorted.length
    }
    return HttpResponse.json(body)
  }),

  // E-02 GET /events/{event_id}. 목록 mock과 같은 원본에서 만든다 (fixtures/eventDetails.ts)
  // 화면 확인용: DETAIL_SERVER_ERROR_EVENT_ID는 500 (W-03 오류 화면 확인)
  // UUID 형식이 아닌 event_id는 400 INVALID_PARAMETER
  http.get<{ eventId: string }, never, EventDetail | ApiErrorBody>(`${BASE}/events/:eventId`, ({ params }) => {
    if (params.eventId === DETAIL_SERVER_ERROR_EVENT_ID) {
      return errorResponse(500, 'INTERNAL_ERROR', '화면 확인용 mock 오류입니다.')
    }
    if (!UUID_PATTERN.test(params.eventId)) return invalidParameter('event_id는 UUID 형식이어야 합니다.')
    const detail = findDetail(params.eventId)
    if (detail == null) return eventNotFound()
    return HttpResponse.json<EventDetail>(detail)
  }),

  // E-03 GET /events/{event_id}/detections (API 설계서 7.3). 합성 좌표 (fixtures/eventDetections.ts)
  http.get<{ eventId: string }, never, EventDetections | ApiErrorBody>(
    `${BASE}/events/:eventId/detections`,
    ({ params }) => {
      const detail = findDetail(params.eventId)
      if (detail == null) return eventNotFound()
      return HttpResponse.json<EventDetections>(toEventDetections(detail))
    },
  ),

  // E-04 GET /events/{event_id}/clip?segment_start_at= (API 설계서 7.4). 영상 대신 상태별 오류만 돌려준다
  http.get<{ eventId: string }>(`${BASE}/events/:eventId/clip`, ({ request, params }) => {
    const detail = findDetail(params.eventId)
    if (detail == null) return eventNotFound()
    const clip = detail.clip
    const known = clip != null ? CLIP_ERRORS[clip.status] : undefined
    if (known) return errorResponse(...known)
    const raw = new URL(request.url).searchParams.get('segment_start_at')
    if (raw != null && !clip?.segments.some((s) => String(s.start_at) === raw)) {
      return errorResponse(404, 'CLIP_SEGMENT_NOT_FOUND', '구간 목록을 다시 조회하세요.')
    }
    return errorResponse(502, 'UPSTREAM_ERROR', 'mock에는 재생할 영상이 없습니다.')
  }),
]

/**
 * 화면 확인용 콘솔 함수 (mock 모드에서만 window.__mockEvents). 새로고침하면 사라진다
 * - addUnlabeled(count): 최근 7일에 라벨 없는 이벤트를 더한다(기본 7000건 = 하루 약 1,000건 × 7일). 더한 뒤 W-05를 다시 연다
 * - removeAdded(): addUnlabeled로 더한 이벤트를 모두 뺀다
 */
export const mockEventControls = {
  addUnlabeled(count = 7000) {
    if (!Number.isInteger(count) || count < 1) return console.warn('[mockEvents] count는 1 이상의 정수입니다.')
    mockEvents.push(...bulkUnlabeledEvents(count))
    console.info(`[mockEvents] 라벨 없는 이벤트 ${count}건을 더했습니다. 라벨 검토 화면을 다시 여십시오.`)
  },
  removeAdded() {
    const before = mockEvents.length
    for (let i = mockEvents.length - 1; i >= 0; i--) if (isBulkEvent(mockEvents[i])) mockEvents.splice(i, 1)
    console.info(`[mockEvents] 더한 이벤트 ${before - mockEvents.length}건을 뺐습니다.`)
  },
}
