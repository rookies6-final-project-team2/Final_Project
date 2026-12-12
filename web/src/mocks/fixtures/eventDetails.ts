import type { EventListItem, EventType } from '../../types/event.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import { mockCameras } from './cameras.ts'

// E-02 상세 mock: 목록 mock(fixtures/events.ts) 한 행을 API 설계서 7.2 모양으로 바꾼다
// 목록과 상세가 같은 원본을 써서 값이 어긋나지 않는다. 목록에 없는 값은 아래 규칙으로 채운다

const SEC = 1000

/**
 * ROI 진입부터 판정 조건 충족까지 걸린 시간 (started_at − entered_at)
 * TODO(mock 임시 값): 실제 값은 엔진이 보낸다. 체류 시간 표시 확인용
 */
const ENTER_LEAD_MS: Record<EventType, number> = {
  intrusion: 2 * SEC,
  leaving: 15 * SEC,
  loitering: 30 * SEC,
  fall: 20 * SEC,
}

/** 사람별 재생 범위 앞뒤 여유 (API 설계서 7.2) */
const CLIP_MARGIN_MS = 10 * SEC

/** 판정 결과가 있는 즉시 판정 상태 */
const QUICK_DONE = ['PERSON', 'NOT_PERSON']

/** mock 관제 요원 이름 (출동·출동 안 함·라벨 기록자) */
const MOCK_OPERATOR = 'operator1'

export function toEventDetail(item: EventListItem): EventDetail {
  const enteredAt = item.started_at - (ENTER_LEAD_MS[item.type] ?? 0)
  const quickDone = QUICK_DONE.includes(item.quick_status)
  const isClipType = item.type === 'loitering' || item.type === 'fall'
  const clipStart = enteredAt - CLIP_MARGIN_MS
  const clipEnd = (item.ended_at ?? item.started_at) + CLIP_MARGIN_MS

  // 구간 판정은 배회·쓰러짐만. 성공 결과는 DONE일 때만 있다
  const clipAssessment: EventDetail['clip_assessment'] =
    isClipType && item.clip_status != null
      ? {
          status: item.clip_status,
          attempt: 1,
          last_success:
            item.clip_status === 'DONE'
              ? {
                  attempt: 1,
                  reason: 'initial',
                  start_at: clipStart,
                  end_at: item.started_at + 3 * SEC,
                  summary: item.summary,
                  description: null,
                  action: null,
                  is_false_positive: item.priority === 'LOW',
                  reasons: [],
                  dispatch_needed: item.dispatch_needed,
                  // TODO(mock 임시 값)
                  confidence: 0.8,
                  timeline: [],
                  appearance: null,
                }
              : null,
        }
      : null

  return {
    event_id: item.event_id,
    camera_id: item.camera_id,
    camera_name: item.camera_name,
    is_ir: mockCameras.find((c) => c.camera_id === item.camera_id)?.is_ir ?? false,
    track_id: item.track_id,
    roi_id: item.roi_id,
    type: item.type,
    state: item.state,
    // 구조가 문서에 없어 값을 만들지 않는다
    rule: null,
    entered_at: enteredAt,
    started_at: item.started_at,
    ended_at: item.ended_at,
    // 값 출처: docs/interface/samples/event_end.json
    end_reason: item.ended_at == null ? null : 'condition_cleared',
    updated_at: item.updated_at,
    priority: item.priority,
    quick: {
      status: item.quick_status,
      summary: quickDone ? item.summary : null,
      confidence: quickDone ? 0.9 : null,
    },
    appearance: null,
    clip: {
      start_at: clipStart,
      end_at: clipEnd,
      status: 'ready',
      segments: [{ start_at: clipStart, end_at: clipEnd }],
      gaps: [],
      url: null,
    },
    // 중간 발표 시연 카드는 이미지 없이 표시한다 (API 설계서 7.2)
    snapshot: null,
    clip_assessment: clipAssessment,
    // 구간 판정 성공 결과가 있으면 그 값, 없으면 quick NOT_PERSON 여부 (API 설계서 7.2)
    suspected_false_positive:
      clipAssessment?.last_success?.is_false_positive ?? item.quick_status === 'NOT_PERSON',
    review: {
      status: item.review_status,
      reviewed_by: item.review_status === 'WAITING' ? null : MOCK_OPERATOR,
      reviewed_at: item.reviewed_at,
    },
    dispatch:
      item.dispatch_id != null && item.dispatch_status != null
        ? {
            dispatch_id: item.dispatch_id,
            status: item.dispatch_status,
            event_ids: [item.event_id],
            assignee: null,
            assigned_at: null,
            sent_at: null,
            completed_at: null,
            appearance_status: null,
          }
        : null,
    operator_label:
      item.operator_label != null
        ? {
            label: item.operator_label,
            false_positive_type: null,
            memo: null,
            labeled_by: MOCK_OPERATOR,
            labeled_at: item.updated_at,
          }
        : null,
  }
}
