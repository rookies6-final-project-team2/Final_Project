import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { groupRowsMaxHeight } from '../components/events/eventColumns.ts'
import EventFilterBar from '../components/events/EventFilterBar.tsx'
import EventGroup from '../components/events/EventGroup.tsx'
import { useEventList } from '../hooks/useEventList.ts'
import { useInfiniteEventList } from '../hooks/useInfiniteEventList.ts'
import {
  DEFAULT_FILTERS,
  buildGroupQueries,
  parseListParams,
  serializeListParams,
  type EventListFilters,
  type ListParams,
  type Tab,
} from '../lib/eventListParams.ts'

const TABS: { id: Tab; label: string }[] = [
  { id: 'all', label: '전체' },
  { id: 'waiting', label: '판단 대기' },
  { id: 'done', label: '판단 완료' },
]

// W-02 이벤트 목록 (화면설계서 W-02, 3.4 그룹·정렬·묶음 규칙)
// 탭·정렬·필터는 URL에 두어 상세에서 돌아오거나 새로고침해도 유지한다
function EventListPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const params = parseListParams(searchParams)
  const { tab, sort, filters } = params
  const [doneExpanded, setDoneExpanded] = useState(false)

  const update = (next: Partial<ListParams>) => {
    setSearchParams(serializeListParams({ ...params, ...next }), { replace: true })
  }

  // 탭마다 고를 수 있는 관제 판단 값이 달라 탭을 바꾸면 관제 판단 필터만 지운다
  const changeTab = (nextTab: Tab) =>
    update({ tab: nextTab, filters: { ...filters, reviewStatus: null } })
  const changeFilters = (next: Partial<EventListFilters>) =>
    update({ filters: { ...filters, ...next } })
  const resetFilters = () => update({ filters: DEFAULT_FILTERS })

  // 판단 대기 탭 배지: 필터와 무관한 대기 전체 건수 (include_total=true의 total_count)
  const waitingCount = useEventList({
    review_status: ['WAITING'],
    include_total: true,
    size: 1,
  })

  // 그룹마다 필터 + review_status 교집합 + priority + sort로 나눠 조회 (화면설계서 3.4)
  const plans = buildGroupQueries(tab, sort, filters)
  const needCheck = useInfiniteEventList(plans.needCheck.query, plans.needCheck.visible)
  const suspected = useInfiniteEventList(plans.suspected.query, plans.suspected.visible)
  const done = useInfiniteEventList(plans.done.query, plans.done.visible)

  const waitingTotal = waitingCount.data?.total_count
  // 확인 필요·오탐 의심이 화면 높이를 나눠 쓴다
  const rowsMaxHeight = groupRowsMaxHeight(
    [plans.needCheck, plans.suspected].filter((p) => p.visible).length,
    tab === 'all' && plans.done.visible,
  )

  return (
    <div className="flex flex-col gap-4">
      <h1 className="sr-only">이벤트 목록</h1>

      {/* 탭 (W-02 #1) */}
      <div role="tablist" className="flex gap-2 border-b border-line">
        {TABS.map(({ id, label }) => {
          const active = tab === id
          return (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => changeTab(id)}
              className={`-mb-px flex h-12 items-center gap-2 border-b-2 px-3.5 text-sm ${
                active
                  ? 'border-ivory font-bold text-ivory'
                  : 'border-transparent text-mute hover:text-ivory'
              }`}
            >
              {label}
              {id === 'waiting' && (
                <span className="min-w-5 rounded-full bg-raised px-1.5 text-xs text-ivory">
                  {waitingTotal ?? ''}
                </span>
              )}
            </button>
          )
        })}
      </div>

      {/* 필터·정렬 (W-02 #2·#3) */}
      <EventFilterBar
        tab={tab}
        sort={sort}
        filters={filters}
        onFiltersChange={changeFilters}
        onSortChange={(next) => update({ sort: next })}
        onReset={resetFilters}
      />

      {/* 그룹마다 상자 하나 (제목 줄 → 열 이름 줄 → 행), 그룹 사이 24px */}
      <div className="flex flex-col gap-6">
        {/* 확인 필요·오탐 의심: 최소 6행, 화면이 높으면 더 보인다. 넘으면 상자 안 스크롤 */}
        {plans.needCheck.visible && (
          <EventGroup
            list={needCheck}
            title="확인 필요"
            tone="red"
            bundles
            rowsMaxHeight={rowsMaxHeight}
          />
        )}
        {plans.suspected.visible && (
          <EventGroup
            list={suspected}
            title="오탐 의심"
            tone="amber"
            bundles
            rowsMaxHeight={rowsMaxHeight}
          />
        )}

        {/* 판단 완료(전체 탭): 기본 접힘, 펼치면 높이 제한 없이 페이지 스크롤 */}
        {tab === 'all' && plans.done.visible && (
          <EventGroup
            list={done}
            title="판단 완료"
            collapsible={
              plans.doneForcedOpen
                ? undefined
                : {
                    expanded: doneExpanded,
                    onToggle: () => setDoneExpanded((v) => !v),
                  }
            }
          />
        )}

        {tab === 'done' && (
          <EventGroup
            list={done}
            markLowPriority
          />
        )}
      </div>
    </div>
  )
}

export default EventListPage
