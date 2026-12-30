import { Image } from 'react-native'
import type { Dispatch, DispatchEvent } from '../types/dispatch'
import type { ClipAssessment, EventDetail, EventSnapshot } from '../types/event'

/** 배회의 구간 판정 설명. D-03에는 없고 상세에만 있다 */
const LOITERING_DESCRIPTION = '출입문 앞에서 멈췄다가 안쪽을 들여다보고 다시 걸어감.'

/** 직접 그린 골목 그림. 앉은 사람과 선 사람이 있다 */
const PICTURE_URL = Image.resolveAssetSource(require('./snapshot.png'))!.uri
const SITTING_PERSON: EventSnapshot['bbox'] = [0.623, 0.478, 0.697, 0.669]
const STANDING_PERSON: EventSnapshot['bbox'] = [0.217, 0.469, 0.298, 0.864]

/** 아직 올라가지 않았거나 보관 기간이 지난 사진. 불러오면 실패한다 */
const MISSING_URL = 'https://mock.invalid/snapshot.jpg'

/** 준비 중인 사진이 나올 때까지 상세를 조회하는 횟수. 처음 조회와 다시 조회 두 번 */
const FETCHES_UNTIL_UPLOADED = 3

/** 이벤트별로 상세를 조회한 횟수 */
const fetchCounts = new Map<string, number>()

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
    snapshot: snapshot(dispatch, event),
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

/** 진행 중인 출동의 두 번째 이벤트는 사진이 늦게 올라온다. 이탈은 보관 기간이 지났고, 쓰러짐은 사진이 없다 */
function snapshot(dispatch: Dispatch, { event_id, type, started_at }: DispatchEvent): EventSnapshot | null {
  if (type === 'fall') return null
  if (type === 'leaving') return { ts: started_at, url: MISSING_URL, bbox: SITTING_PERSON }
  if (event_id === dispatch.events[0]?.event_id) {
    return { ts: started_at, url: PICTURE_URL, bbox: SITTING_PERSON }
  }
  const fetchCount = (fetchCounts.get(event_id) ?? 0) + 1
  fetchCounts.set(event_id, fetchCount)
  const isUploaded = dispatch.status === 'COMPLETED' || fetchCount >= FETCHES_UNTIL_UPLOADED
  return { ts: started_at, url: isUploaded ? PICTURE_URL : MISSING_URL, bbox: STANDING_PERSON }
}

/** 배회만 판정에 성공한 것으로 두고, 쓰러짐은 결과가 없는 상황을 본다 */
function clipAssessment({ type }: DispatchEvent, summary: string | null): ClipAssessment | null {
  if (type === 'loitering') {
    return { last_success: { summary, description: LOITERING_DESCRIPTION } }
  }
  return type === 'fall' ? { last_success: null } : null
}
