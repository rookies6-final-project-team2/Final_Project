// W-02 화면 상태(탭·정렬·필터) ↔ URL search params
// 상세에서 돌아오거나 새로고침해도 유지되도록 URL에 둔다. 기본값은 URL에서 생략한다
import type { EventListQuery, EventType, ReviewStatus } from '../types/event.ts'
import { isDateString, kstDayEndMs, kstDayStartMs } from './time.ts'

export type Tab = 'all' | 'waiting' | 'done'
export type ListSort = 'desc' | 'asc'

/** 정렬 드롭다운 선택지. 대시보드·이벤트 목록·라벨 검토가 같은 문구를 쓴다 */
export const SORT_OPTIONS: { value: ListSort; label: string }[] = [
  { value: 'desc', label: '최신순' },
  { value: 'asc', label: '과거순' },
]

/** 종류 필터 순서 (Figma: 침입, 배회, 이탈, 쓰러짐) */
export const ALL_TYPES: EventType[] = ['intrusion', 'loitering', 'leaving', 'fall']

const REVIEW_STATUSES: ReviewStatus[] = ['WAITING', 'REJECTED', 'DISPATCHED']

export interface EventListFilters {
  /** 기간 시작일 "YYYY-MM-DD" (KST). null이면 제한 없음 */
  from: string | null
  /** 기간 종료일 "YYYY-MM-DD" (KST). null이면 제한 없음 */
  to: string | null
  /** 카메라 단일 선택. null이면 전체 */
  cameraId: string | null
  /** 종류 다중 선택. 기본은 전체 */
  types: EventType[]
  /** 관제 판단 단일 선택. null이면 전체 */
  reviewStatus: ReviewStatus | null
}

export interface ListParams {
  tab: Tab
  sort: ListSort
  filters: EventListFilters
}

export const DEFAULT_FILTERS: EventListFilters = {
  // 기간 기본값은 전체 기간(from·to 없음)
  // TODO(운영 시 '오늘' 기본값 검토): 화면설계서에 기본값이 없어 개발용 mock(11월 날짜)이 보이도록 전체 기간으로 둠
  from: null,
  to: null,
  cameraId: null,
  types: ALL_TYPES,
  reviewStatus: null,
}

/** 탭마다 고를 수 있는 관제 판단 값. 판단 대기 탭은 필터 없음 */
export function reviewStatusOptionsFor(tab: Tab): ReviewStatus[] {
  if (tab === 'waiting') return []
  if (tab === 'done') return ['REJECTED', 'DISPATCHED']
  return REVIEW_STATUSES
}

export function parseListParams(sp: URLSearchParams): ListParams {
  const tabRaw = sp.get('tab')
  const tab: Tab = tabRaw === 'waiting' || tabRaw === 'done' ? tabRaw : 'all'
  const sort: ListSort = sp.get('sort') === 'asc' ? 'asc' : 'desc'

  const from = sp.get('from')
  const to = sp.get('to')

  const typesRaw = sp.getAll('type')
  const types = ALL_TYPES.filter((t) => typesRaw.includes(t))

  const reviewRaw = sp.get('review_status') as ReviewStatus | null
  const reviewStatus =
    reviewRaw != null && reviewStatusOptionsFor(tab).includes(reviewRaw)
      ? reviewRaw
      : null

  return {
    tab,
    sort,
    filters: {
      from: isDateString(from) ? from : null,
      to: isDateString(to) ? to : null,
      cameraId: sp.get('camera_id') || null,
      types: types.length > 0 ? types : ALL_TYPES,
      reviewStatus,
    },
  }
}

export function serializeListParams({ tab, sort, filters }: ListParams): URLSearchParams {
  const sp = new URLSearchParams()
  if (tab !== 'all') sp.set('tab', tab)
  if (sort !== 'desc') sp.set('sort', sort)
  if (filters.from) sp.set('from', filters.from)
  if (filters.to) sp.set('to', filters.to)
  if (filters.cameraId) sp.set('camera_id', filters.cameraId)
  if (filters.types.length < ALL_TYPES.length) {
    for (const t of filters.types) sp.append('type', t)
  }
  if (filters.reviewStatus) sp.set('review_status', filters.reviewStatus)
  return sp
}

/**
 * 필터 → E-01 쿼리 (관제 판단은 그룹마다 다르게 합치므로 제외)
 * 기간은 KST 하루 단위: from = 시작일 00:00, to = 종료일 23:59:59.999
 * 종류가 전체면 type을 보내지 않는다
 */
export function filtersToQuery(
  filters: EventListFilters,
): Pick<EventListQuery, 'from' | 'to' | 'camera_id' | 'type'> {
  return {
    from: filters.from ? kstDayStartMs(filters.from) : undefined,
    to: filters.to ? kstDayEndMs(filters.to) : undefined,
    camera_id: filters.cameraId ? [filters.cameraId] : undefined,
    type: filters.types.length < ALL_TYPES.length ? filters.types : undefined,
  }
}

/** 그룹의 review_status와 관제 판단 필터의 교집합. 비면 그 그룹은 조회하지 않는다 */
export function intersectReviewStatus(
  group: ReviewStatus[],
  filter: ReviewStatus | null,
): ReviewStatus[] {
  return filter == null ? group : group.filter((s) => s === filter)
}

const WAITING_STATUSES: ReviewStatus[] = ['WAITING']
const DONE_STATUSES: ReviewStatus[] = ['REJECTED', 'DISPATCHED']

export type GroupId = 'needCheck' | 'suspected' | 'done'

/** 그룹 조회 쿼리 (cursor·size·include_total은 조회 훅이 붙인다) */
export type GroupQuery = Omit<EventListQuery, 'cursor' | 'size' | 'include_total'>

export interface GroupPlan {
  /** 이 탭·필터에서 그룹을 보이고 조회하는지 */
  visible: boolean
  query: GroupQuery
}

export interface GroupPlans {
  needCheck: GroupPlan
  suspected: GroupPlan
  done: GroupPlan
  /** 전체 탭에서 관제 판단을 출동 안 함·출동으로 골라 판단 완료 그룹만 남았으면 펼쳐 둔다 */
  doneForcedOpen: boolean
}

/**
 * 탭·정렬·필터 → 그룹별 조회 계획 (화면설계서 W-02 #1·#5, 3.4)
 * - 확인 필요 = WAITING+NORMAL, 오탐 의심 = WAITING+LOW (전체·판단 대기 탭)
 * - 판단 완료 = REJECTED|DISPATCHED (전체·판단 완료 탭)
 * - 그룹의 review_status와 관제 판단 필터의 교집합이 비면 그 그룹은 숨기고 조회하지 않는다
 */
export function buildGroupQueries(
  tab: Tab,
  sort: ListSort,
  filters: EventListFilters,
): GroupPlans {
  const base = { ...filtersToQuery(filters), sort }
  const waiting = intersectReviewStatus(WAITING_STATUSES, filters.reviewStatus)
  const done = intersectReviewStatus(DONE_STATUSES, filters.reviewStatus)
  const showWaiting = tab !== 'done' && waiting.length > 0
  const showDone = tab !== 'waiting' && done.length > 0

  return {
    needCheck: {
      visible: showWaiting,
      query: { ...base, review_status: waiting, priority: 'NORMAL' },
    },
    suspected: {
      visible: showWaiting,
      query: { ...base, review_status: waiting, priority: 'LOW' },
    },
    done: { visible: showDone, query: { ...base, review_status: done } },
    doneForcedOpen: tab === 'all' && filters.reviewStatus != null && showDone,
  }
}

/** 필터가 기본값과 같은지 ([초기화] 활성 여부) */
export function isDefaultFilters(filters: EventListFilters): boolean {
  return serializeListParams({ tab: 'all', sort: 'desc', filters }).toString() === ''
}
