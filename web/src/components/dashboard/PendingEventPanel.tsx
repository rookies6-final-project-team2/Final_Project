import { useEventList } from '../../hooks/useEventList.ts'
import type { PendingGroupCollapsed, PendingGroupKey } from '../../hooks/usePendingGroupCollapse.ts'
import type { PendingEvents } from '../../hooks/usePendingEvents.ts'
import type { ListSort } from '../../lib/eventListParams.ts'
import Dropdown, { type DropdownOption } from '../Dropdown.tsx'
import PendingEventGroup, { type CardSelectionProps } from './PendingEventGroup.tsx'

const SORT_OPTIONS: DropdownOption<ListSort>[] = [
  { value: 'desc', label: '최신순' },
  { value: 'asc', label: '과거순' },
]

interface PendingEventPanelProps extends CardSelectionProps {
  pending: PendingEvents
  sort: ListSort
  onSortChange: (sort: ListSort) => void
  collapsed: PendingGroupCollapsed
  onToggleCollapsed: (key: PendingGroupKey) => void
}

// 처리할 이벤트 패널 (화면설계서 W-01 #5~#9)
// 판단 대기 그룹 조회는 페이지(usePendingEvents)가 하고, 여기서는 그리기만 한다
// 확인 필요·오탐 의심을 세로로 나누고 그룹마다 따로 스크롤한다. 둘 다 있으면 높이 6:4,
// 한쪽이 비거나 접혀 있으면 그 그룹은 제목 줄(+안내 한 줄)만 차지하고 나머지 높이는 다른 그룹이 쓴다
// 하단 안내 "판단 완료 시 목록에서 제외됩니다."(화면설계서 W-01 #9)는 두지 않는다
// 폭은 영상 영역을 넓히려고 카드 두 줄이 잘리지 않는 최소에 가깝게 둔다(1280: 360px, 1920: 384px)
// TODO(팀 확인, #85): 패널 폭·머리줄 44px(Figma 56px)·좌우 여백 12px는 Figma와 다름
function PendingEventPanel({
  pending,
  sort,
  onSortChange,
  collapsed,
  onToggleCollapsed,
  ...selection
}: PendingEventPanelProps) {
  const { needCheck, suspected } = pending

  // 남은 건수: W-02 판단 대기 탭 배지와 같은 쿼리라 캐시를 같이 쓴다
  const waitingCount = useEventList({
    review_status: ['WAITING'],
    include_total: true,
    size: 1,
  })

  const allEmpty =
    needCheck.isSuccess &&
    suspected.isSuccess &&
    needCheck.items.length === 0 &&
    suspected.items.length === 0
  const remaining = waitingCount.data?.total_count
  // 비었거나 접힌 그룹은 제목 줄 높이만 쓴다. 불러오는 중·오류는 내용이 있는 것으로 보고 높이를 나눈다
  const needCheckCompact =
    collapsed.needCheck || (needCheck.isSuccess && needCheck.items.length === 0)
  const suspectedCompact =
    collapsed.suspected || (suspected.isSuccess && suspected.items.length === 0)
  const sizeOf = (compact: boolean, otherCompact: boolean, share: string) =>
    compact ? 'shrink-0' : otherCompact ? 'flex-1' : share

  return (
    <aside
      aria-labelledby="pending-title"
      className="flex w-[clamp(360px,20vw,400px)] shrink-0 flex-col overflow-hidden rounded-lg border border-line2 bg-panel"
    >
      <div className="flex h-11 shrink-0 items-center gap-2 border-b border-line px-3">
        <h2 id="pending-title" className="text-sm font-bold text-ivory">
          처리할 이벤트
        </h2>
        {/* 남은 건수 빨간 배지 (Figma 디자인 v0.3). total_count를 모르면 그리지 않는다 */}
        {remaining != null && (
          <span
            aria-label={`남은 ${remaining}건`}
            className="min-w-6 rounded-full bg-red px-2 text-center text-[13px] font-bold text-ivory"
          >
            {remaining}
          </span>
        )}
        <div className="ml-auto">
          <Dropdown label="정렬" value={sort} options={SORT_OPTIONS} onChange={onSortChange} align="right" />
        </div>
      </div>

      <div className="flex min-h-0 flex-1 flex-col py-3">
        {allEmpty ? (
          <p className="py-10 text-center text-sm text-mute">판단할 이벤트가 없습니다.</p>
        ) : (
          <>
            <PendingEventGroup
              list={needCheck}
              title="확인 필요"
              tone="red"
              emptyText="확인 필요 이벤트가 없습니다."
              collapsed={collapsed.needCheck}
              onToggleCollapsed={() => onToggleCollapsed('needCheck')}
              sizeClass={sizeOf(needCheckCompact, suspectedCompact, 'flex-[6_1_0%]')}
              {...selection}
            />
            {/* 두 그룹 사이 구분선 */}
            <div aria-hidden className="mx-3 my-3 h-px shrink-0 bg-line" />
            <PendingEventGroup
              list={suspected}
              title="오탐 의심"
              tone="amber"
              emptyText="오탐 의심 이벤트가 없습니다."
              collapsed={collapsed.suspected}
              onToggleCollapsed={() => onToggleCollapsed('suspected')}
              sizeClass={sizeOf(suspectedCompact, needCheckCompact, 'flex-[4_1_0%]')}
              {...selection}
            />
          </>
        )}
      </div>

    </aside>
  )
}

export default PendingEventPanel
