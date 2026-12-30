import type { Dispatch, DispatchEvent, EventType } from '../types/dispatch'
import type { Scenario } from './accounts'

const SECOND = 1000
const MINUTE = 60 * SECOND
const HOUR = 60 * MINUTE

// 앱을 켠 시각을 기준으로 만들어 언제 열어도 "오늘" 출동이 보이게 한다
const now = Date.now()

/** mock ID. 실제 값과 같은 UUID v4 모양으로 만든다 */
function mockId(kind: 'd' | 'e', n: number): string {
  return `${kind}0000000-0000-4000-8000-${String(n).padStart(12, '0')}`
}

let eventCount = 0

function mockEvent(type: string, startedAt: number, appearance: string | null = null): DispatchEvent {
  eventCount += 1
  // 문서에 없는 종류도 넣어 볼 수 있게 문자열로 받는다
  return {
    event_id: mockId('e', eventCount),
    type: type as EventType,
    started_at: startedAt,
    appearance,
  }
}

const activeSentAt = now - 3 * MINUTE

const active: Dispatch = {
  dispatch_id: mockId('d', 1),
  status: 'SENT',
  camera_name: '금은방 정문',
  site: '금은방',
  summary: '출입문 앞 노란 선 옆에 한 사람이 앉아 있음',
  sent_at: activeSentAt,
  completed_at: null,
  appearance_status: 'PENDING',
  events: [
    mockEvent('intrusion', activeSentAt - 14 * SECOND),
    mockEvent('intrusion', activeSentAt - 15 * SECOND),
  ],
}

const activeWithoutSummary: Dispatch = {
  dispatch_id: mockId('d', 2),
  status: 'SENT',
  camera_name: '금은방 뒤편 주차장으로 이어지는 좁은 골목 출입구',
  site: '금은방 별관 지하 1층 물품 보관 구역',
  summary: null,
  sent_at: activeSentAt,
  completed_at: null,
  appearance_status: 'FAILED',
  events: [
    mockEvent('fall', activeSentAt - 20 * SECOND),
    mockEvent('climbing', activeSentAt - 25 * SECOND),
  ],
}

const completedSamples: {
  camera: string
  types: EventType[]
  summary: string | null
  appearance: string | null
}[] = [
  { camera: '금은방 정문', types: ['leaving'], summary: '출입구 앞에 사람 1명이 서 있음', appearance: '검은색 상의, 청바지' },
  { camera: '매장 내부', types: ['loitering', 'intrusion'], summary: '한 사람이 매장 앞을 여러 번 오감', appearance: '검은색 상의, 회색 바지, 검은색 배낭' },
  { camera: '금은방 정문', types: ['intrusion'], summary: '통제 시간에 한 사람이 출입문 앞에 서 있음', appearance: '주황색 모자, 검은색 상의, 청바지' },
  { camera: '매장 내부', types: ['fall'], summary: null, appearance: null },
]

/** 처리 완료 25건. 약 5시간 간격이라 여러 날짜에 걸치고, 한 번에 20건씩 불러오면 두 페이지가 된다 */
const completed: Dispatch[] = Array.from({ length: 25 }, (_, i) => {
  const sample = completedSamples[i % completedSamples.length]!
  const sentAt = now - 40 * MINUTE - i * 5 * HOUR
  return {
    dispatch_id: mockId('d', 100 + i),
    status: 'COMPLETED',
    camera_name: sample.camera,
    site: '금은방',
    summary: sample.summary,
    sent_at: sentAt,
    completed_at: sentAt + 13 * MINUTE + i * SECOND,
    appearance_status: sample.appearance ? 'DONE' : null,
    events: sample.types.map((type, order) =>
      mockEvent(type, sentAt - (20 + order * 5) * SECOND, sample.appearance),
    ),
  }
})

/** 발송 최신순 */
export const mockDispatches: Record<Scenario, Dispatch[]> = {
  normal: [active, ...completed],
  empty: [],
  unstable: [active, ...completed],
  edge: [activeWithoutSummary, ...completed.slice(0, 4)],
}
