import type { ChipTone } from '../components/Chip'
import type { DispatchListStatus, EventType } from '../types/dispatch'

interface ChipDisplay {
  label: string
  tone: ChipTone
}

// 화면설계서 4.3
const EVENT_TYPES: Record<EventType, ChipDisplay> = {
  intrusion: { label: '침입', tone: 'red' },
  loitering: { label: '배회', tone: 'neutral' },
  leaving: { label: '이탈', tone: 'neutral' },
  fall: { label: '쓰러짐', tone: 'neutral' },
}

const STATUSES: Record<DispatchListStatus, ChipDisplay> = {
  SENT: { label: '출동 중', tone: 'red' },
  COMPLETED: { label: '처리 완료', tone: 'green' },
}

/** 모르는 값은 원문을 그대로 보여 준다 */
function lookUp(displays: Record<string, ChipDisplay>, value: string): ChipDisplay {
  return displays[value] ?? { label: value, tone: 'neutral' }
}

export function eventTypeDisplay(type: EventType): ChipDisplay {
  return lookUp(EVENT_TYPES, type)
}

export function dispatchStatusDisplay(status: DispatchListStatus): ChipDisplay {
  return lookUp(STATUSES, status)
}

export const NO_SUMMARY = '상황 설명이 없습니다.'
