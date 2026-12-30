import type { Dispatch, DispatchEvent } from '../types/dispatch'
import type { ClipAssessment, EventDetail } from '../types/event'

/** 배회의 구간 판정 설명. D-03에는 없고 상세에만 있다 */
const LOITERING_DESCRIPTION = '출입문 앞에서 멈췄다가 안쪽을 들여다보고 다시 걸어감.'

/** 목록의 출동과 내용이 어긋나지 않도록 D-03 mock에서 E-02 응답을 만든다 */
export function mockEventDetail(dispatch: Dispatch, event: DispatchEvent): EventDetail {
  const { dispatch_id, status, camera_name, summary, completed_at, appearance_status } = dispatch
  return {
    event_id: event.event_id,
    type: event.type,
    camera_name,
    started_at: event.started_at,
    quick: { summary },
    appearance: event.appearance === null ? null : { description: event.appearance },
    snapshot: null,
    clip_assessment: clipAssessment(event, summary),
    dispatch: {
      dispatch_id,
      status,
      event_ids: dispatch.events.map(({ event_id }) => event_id),
      completed_at,
      appearance_status,
    },
  }
}

/** 배회만 판정에 성공한 것으로 두고, 쓰러짐은 결과가 없는 상황을 본다 */
function clipAssessment({ type }: DispatchEvent, summary: string | null): ClipAssessment | null {
  if (type === 'loitering') {
    return { last_success: { summary, description: LOITERING_DESCRIPTION } }
  }
  return type === 'fall' ? { last_success: null } : null
}
