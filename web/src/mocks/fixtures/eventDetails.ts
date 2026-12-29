import type { EventListItem, EventType } from '../../types/event.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import { mockCameras } from './cameras.ts'
import { detailScenarios } from './detailScenarios.ts'
import { mockEvents } from './events.ts'
import { storedLabelDetails } from './labels.ts'

// E-02 상세 mock: 목록 mock(fixtures/events.ts) 한 행을 API 설계서 7.2 모양으로 바꾼다
// 목록과 상세가 같은 원본을 써서 값이 어긋나지 않는다. 목록에 없는 값은 아래 규칙으로 채운다
// entered_at·rule·end_reason은 docs/interface/samples의 MQTT 이벤트 샘플 값을 따른다
// 그 밖의 채운 값(quick confidence, clip, clip_assessment, appearance, review·dispatch·라벨 기록자, 출동 단계 시각)은 화면 확인용 추가 데이터
// W-03 녹화 영상 상태는 detailScenarios.ts에서 이벤트별로 바꾼다

const SEC = 1000

/**
 * ROI 진입부터 판정 조건 충족까지 걸린 시간 (started_at − entered_at)
 * 침입 1초 event_start.json · 배회 30초 event_loitering_start.json · 쓰러짐 2초 event_fall_start.json
 */
const ENTER_LEAD_MS: Record<EventType, number> = {
  intrusion: 1 * SEC,
  // 화면 확인용 임시 값: 이탈 샘플이 없다
  leaving: 15 * SEC,
  loitering: 30 * SEC,
  fall: 2 * SEC,
}

/** 판정 기준값 공통 키 (samples 이벤트 3종 공통) */
const RULE_COMMON = { min_conf: 0.1, track_lost_ms: 1500, cooldown_ms: 10000 }

/**
 * 엔진에 적용된 기준값 (E-02 rule). 종류별 값은 samples 이벤트의 rule 그대로
 * 이탈은 샘플이 없어 null
 */
const RULE_BY_TYPE: Partial<Record<EventType, Record<string, unknown>>> = {
  // event_start.json · event_end.json
  intrusion: {
    type: 'intrusion',
    min_ms: 1000,
    clear_ms: 2000,
    schedule: {
      tz: 'Asia/Seoul',
      windows: [{ days: [1, 2, 3, 4, 5, 6, 7], start: '22:00', end: '07:00' }],
    },
    ...RULE_COMMON,
  },
  // event_loitering_start.json
  loitering: { type: 'loitering', dwell_ms: 30000, clear_ms: 3000, schedule: null, ...RULE_COMMON },
  // event_fall_start.json
  fall: {
    type: 'fall',
    aspect_ratio_min: 1.2,
    hold_ms: 2000,
    clear_ms: 3000,
    schedule: null,
    ...RULE_COMMON,
  },
}

/** 사람별 재생 범위 앞뒤 여유 (API 설계서 7.2) */
const CLIP_MARGIN_MS = 10 * SEC

/** 판정 결과가 있는 즉시 판정 상태 */
const QUICK_DONE = ['PERSON', 'NOT_PERSON']

/** mock 관제 요원 이름 (출동·출동 안 함·라벨 기록자) */
const MOCK_OPERATOR = 'operator1'
/** mock 출동 요원 이름 (출동 배치 대상) */
const MOCK_RESPONDER = 'responder1'

/** 구간 판정 결과의 인상착의 (배회·쓰러짐). 구조는 문서에 없어 {source, description}으로 둔다 */
const CLIP_APPEARANCE = { source: 'clip', description: '어두운 외투, 청바지' }
/** 출동 확정 후 인상착의 단계 결과 (침입·이탈) */
const DISPATCH_APPEARANCE = { source: 'appearance', description: '회색 상의, 검은색 바지, 검은 모자' }

/** 인상착의 단계를 요청하는 종류: 구간 판정이 없는 침입·이탈 (API 설계서 8장) */
const needsAppearanceStep = (type: EventType) => type === 'intrusion' || type === 'leaving'

/**
 * 출동 정보 (API 설계서 7.2 dispatch). 목록의 dispatch_id·dispatch_status에서 만든다
 * 배치·발송은 판단 1·2초 뒤, 처리 완료는 이벤트 변경 시각. 대기자가 없는 PENDING이면 배치 전(null)
 * 인상착의 단계는 묶인 이벤트에 침입·이탈이 있을 때만: 발송 완료면 PENDING, 처리 완료면 DONE
 */
function toDispatch(item: EventListItem): EventDetail['dispatch'] {
  if (item.dispatch_id == null || item.dispatch_status == null) return null
  const members = mockEvents.filter((e) => e.dispatch_id === item.dispatch_id)
  const status = item.dispatch_status
  const reviewedAt = item.reviewed_at ?? item.updated_at
  const assigned = status !== 'PENDING'
  const sent = status === 'SENT' || status === 'COMPLETED'
  return {
    dispatch_id: item.dispatch_id,
    status,
    // 같은 출동에 묶인 이벤트 전부 (D-01로 여러 건을 한 번에 출동한 경우)
    event_ids: members.map((e) => e.event_id),
    assignee: assigned ? MOCK_RESPONDER : null,
    assigned_at: assigned ? reviewedAt + 1 * SEC : null,
    sent_at: sent ? reviewedAt + 2 * SEC : null,
    completed_at: status === 'COMPLETED' ? Math.max(item.updated_at, reviewedAt + 3 * SEC) : null,
    appearance_status: members.some((e) => needsAppearanceStep(e.type))
      ? status === 'COMPLETED'
        ? 'DONE'
        : 'PENDING'
      : null,
  }
}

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
                  appearance: CLIP_APPEARANCE,
                }
              : null,
        }
      : null

  const dispatch = toDispatch(item)
  // 이 이벤트의 인상착의: 배회·쓰러짐은 구간 판정 결과, 침입·이탈은 인상착의 단계가 끝난 뒤 (API 설계서 7.2·8장)
  const appearance = clipAssessment?.last_success
    ? CLIP_APPEARANCE
    : needsAppearanceStep(item.type) && dispatch?.appearance_status === 'DONE'
      ? DISPATCH_APPEARANCE
      : null

  const detail: EventDetail = {
    event_id: item.event_id,
    camera_id: item.camera_id,
    camera_name: item.camera_name,
    is_ir: mockCameras.find((c) => c.camera_id === item.camera_id)?.is_ir ?? false,
    track_id: item.track_id,
    roi_id: item.roi_id,
    type: item.type,
    state: item.state,
    rule: RULE_BY_TYPE[item.type] ?? null,
    entered_at: enteredAt,
    started_at: item.started_at,
    ended_at: item.ended_at,
    // 값 출처: docs/interface/samples/event_end.json. 이탈은 순간 이벤트라 instant (API 설계서 2.4)
    end_reason: item.ended_at == null ? null : item.type === 'leaving' ? 'instant' : 'condition_cleared',
    updated_at: item.updated_at,
    priority: item.priority,
    quick: {
      status: item.quick_status,
      summary: quickDone ? item.summary : null,
      confidence: quickDone ? 0.9 : null,
    },
    appearance,
    clip: {
      start_at: clipStart,
      end_at: clipEnd,
      status: 'ready',
      segments: [{ start_at: clipStart, end_at: clipEnd }],
      gaps: [],
      url: null,
    },
    // mock에는 근거 프레임 이미지가 없다. null이면 이미지 없이 표시한다 (API 설계서 7.2)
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
    dispatch,
    operator_label:
      item.operator_label != null
        ? {
            label: item.operator_label,
            false_positive_type: null,
            memo: null,
            labeled_by: MOCK_OPERATOR,
            labeled_at: item.updated_at,
            // L-01 mock으로 저장한 값이 있으면 그것을 쓴다 (handlers/labels.ts)
            ...storedLabelDetails.get(item.event_id),
          }
        : null,
  }

  const scenario = detailScenarios[item.event_id]
  return scenario ? { ...detail, ...scenario(detail) } : detail
}
