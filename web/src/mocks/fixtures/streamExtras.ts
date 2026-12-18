import type { EventListItem } from '../../types/event.ts'
import type {
  CameraStatusEventData,
  EventCreatedEventData,
  EventReviewedEventData,
  StreamEventName,
} from '../../types/stream.ts'
import { mockCameras } from './cameras.ts'
import { mockEvents } from './events.ts'

// 화면 확인용 추가 데이터 (원본 mock 아님): S-01 mock이 sse_stream.txt(id 1~9)를 다 보낸 뒤 이어 보내는 메시지
// 형식은 sse_stream.txt와 같고 파일에 없는 필드는 넣지 않는다 (API 설계서 4장)
// 보내기 직전에 mock 원본(mockEvents·mockCameras)도 같은 값으로 바꿔 E-01·C-01 응답과 맞춘다

export interface StreamExtra {
  id: string
  event: StreamEventName
  /** 보내기 직전에 한 번 부른다. mock 원본을 바꾸고 data(JSON 문자열)를 돌려준다 */
  prepare: () => string
}

/** id 12에서 다른 관제 요원이 출동 안 함으로 처리한 것처럼 바꿀 이벤트: cam2 침입 11-23 23:44:20 (대기) */
const REVIEWED_BY_OTHER_EVENT_ID = '40ec398d-c72e-4030-abff-d8a7ff75c8b1'

/** id 10: 새 이벤트. 지금 시각의 cam1 침입(대기·NORMAL)을 목록에 넣고 event.created를 보낸다 */
function prepareCreated(): string {
  const now = Date.now()
  const item: EventListItem = {
    event_id: crypto.randomUUID(),
    camera_id: 'cam1',
    camera_name: '가상 카메라 1',
    type: 'intrusion',
    roi_id: 'roi-store',
    track_id: 21,
    state: 'start',
    started_at: now,
    ended_at: null,
    updated_at: now,
    priority: 'NORMAL',
    quick_status: 'PENDING',
    clip_status: null,
    review_status: 'WAITING',
    reviewed_at: null,
    dispatch_id: null,
    dispatch_status: null,
    dispatch_needed: null,
    operator_label: null,
    summary: null,
  }
  mockEvents.push(item)
  return JSON.stringify({
    event_id: item.event_id,
    camera_id: item.camera_id,
    type: item.type,
    track_id: item.track_id,
    started_at: item.started_at,
    updated_at: item.updated_at,
    priority: item.priority,
    review_status: item.review_status,
  } satisfies EventCreatedEventData)
}

/** id 11: cam2 재연결 중 → 수신 중 */
function prepareCameraOnline(): string {
  const now = Date.now()
  const camera = mockCameras.find((c) => c.camera_id === 'cam2')
  if (camera) {
    camera.status = 'online'
    camera.last_frame_ts = now
  }
  return JSON.stringify({
    camera_id: 'cam2',
    status: 'online',
    last_frame_ts: now,
  } satisfies CameraStatusEventData)
}

/** id 12: 다른 관제 요원이 대기 이벤트 1건을 출동 안 함으로 처리 */
function prepareReviewed(): string {
  const now = Date.now()
  const item = mockEvents.find((e) => e.event_id === REVIEWED_BY_OTHER_EVENT_ID)
  if (item && item.review_status === 'WAITING') {
    item.review_status = 'REJECTED'
    item.reviewed_at = now
    item.updated_at = now
  }
  return JSON.stringify({
    event_id: REVIEWED_BY_OTHER_EVENT_ID,
    review_status: 'REJECTED',
    dispatch_id: null,
    updated_at: item?.updated_at ?? now,
  } satisfies EventReviewedEventData)
}

export const streamExtras: StreamExtra[] = [
  { id: '10', event: 'event.created', prepare: prepareCreated },
  { id: '11', event: 'camera.status', prepare: prepareCameraOnline },
  { id: '12', event: 'event.reviewed', prepare: prepareReviewed },
]
