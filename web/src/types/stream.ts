// S-01 GET /stream SSE data 타입 (API 설계서 4장, docs/interface/mock/api/sse_stream.txt)
// 웹이 처리하는 이벤트 이름만 둔다. 그 밖의 이름(dispatch.* 등)은 듣지 않으므로 무시된다
import type { CameraStatus } from './camera.ts'
import type { EventType, Priority, ReviewStatus } from './event.ts'

/** 웹이 듣는 SSE 이벤트 이름. ping은 연결 유지용이라 듣지 않는다 */
export type StreamEventName = 'camera.status' | 'event.created' | 'event.updated' | 'event.reviewed'

/** camera.status: 엔진 수신 상태 변경 직후. 문서에 없는 status 값도 받는다(표시 매핑에 기본값) */
export interface CameraStatusEventData {
  camera_id: string
  status: CameraStatus | null
  last_frame_ts: number | null
}

/** event.created: 첫 탐지 저장 직후. track_id는 이벤트 대상 */
export interface EventCreatedEventData {
  event_id: string
  camera_id: string
  type: EventType
  track_id: number
  started_at: number
  updated_at: number
  priority: Priority
  review_status: ReviewStatus
}

/** event.updated: 상태·판정·우선순위·라벨·출동 상태 갱신. 상세는 E-02로 다시 조회한다 */
export interface EventUpdatedEventData {
  event_id: string
  updated_at: number
  priority: Priority
}

/** event.reviewed: 출동 확정 또는 출동 안 함 저장 직후. 출동 안 함이면 dispatch_id null */
export interface EventReviewedEventData {
  event_id: string
  review_status: ReviewStatus
  dispatch_id: string | null
  updated_at: number
}

// S-02 GET /stream/detections SSE data 타입 (API 설계서 4.1)

/** S-02 검출 한 명. track_id는 엔진이 추적 번호를 붙이지 못하면 null로 올 수 있다 */
export interface LiveDetectionObject {
  track_id: number | null
  /** [x1, y1, x2, y2], 원본 영상 크기 대비 0~1 */
  bbox: [number, number, number, number]
}

/** event: detections. 카메라별 최신 검출. objects가 빈 목록이면 그 카메라의 박스를 모두 지운다 */
export interface LiveDetectionsEventData {
  camera_id: string
  /** 프레임 시각 (UTC epoch 밀리초) */
  ts: number
  objects: LiveDetectionObject[]
}
