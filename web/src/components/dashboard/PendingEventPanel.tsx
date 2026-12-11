import { useRef } from 'react'
import { useEventList } from '../../hooks/useEventList.ts'
import { useInfiniteEventList } from '../../hooks/useInfiniteEventList.ts'
import type { ListSort } from '../../lib/eventListParams.ts'
import Dropdown, { type DropdownOption } from '../Dropdown.tsx'
import PendingEventGroup from './PendingEventGroup.tsx'

const SORT_OPTIONS: DropdownOption<ListSort>[] = [
  { value: 'desc', label: '최신순' },
  { value: 'asc', label: '과거순' },
]

interface PendingEventPanelProps {
  sort: ListSort
  onSortChange: (sort: ListSort) => void
  checkedIds: ReadonlySet<string>
  onToggleCheck: (eventId: string) => void
}

// 처리할 이벤트 패널 (화면설계서 W-01 #5~#9)
// 판단 대기(WAITING)를 그룹마다 priority + sort로 나눠 조회한다 (3.4). 패널 안에서만 세로 스크롤
// 폭은 영상 영역을 넓히려고 카드 두 줄이 잘리지 않는 최소에 가깝게 둔다(1280: 360px, 1920: 384px)
// TODO(팀 확인, #85): 패널 폭·머리줄 44px(Figma 56px)·좌우 여백 12px는 Figma와 다름
function PendingEventPanel({ sort, onSortChange, checkedIds, onToggleCheck }: PendingEventPanelProps) {
  const scrollRef = useRef<HTMLDivElement>(null)

  // 남은 건수: W-02 판단 대기 탭 배지와 같은 쿼리라 캐시를 같이 쓴다
  const waitingCount = useEventList({
    review_status: ['WAITING'],
    include_total: true,
    size: 1,
  })
  const needCheck = useInfiniteEventList({ review_status: ['WAITING'], priority: 'NORMAL', sort })
  const suspected = useInfiniteEventList({ review_status: ['WAITING'], priority: 'LOW', sort })

  const allEmpty =
    needCheck.isSuccess &&
    suspected.isSuccess &&
    needCheck.items.length === 0 &&
    suspected.items.length === 0
  const remaining = waitingCount.data?.total_count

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

      <div ref={scrollRef} className="scroll-thin min-h-0 flex-1 overflow-y-auto px-3 py-3">
        {allEmpty ? (
          <p className="py-10 text-center text-sm text-mute">판단할 이벤트가 없습니다.</p>
        ) : (
          <div className="flex flex-col gap-6">
            <PendingEventGroup
              list={needCheck}
              title="확인 필요"
              tone="red"
              checkedIds={checkedIds}
              onToggleCheck={onToggleCheck}
              scrollRef={scrollRef}
            />
            <PendingEventGroup
              list={suspected}
              title="오탐 의심"
              tone="amber"
              checkedIds={checkedIds}
              onToggleCheck={onToggleCheck}
              scrollRef={scrollRef}
            />
          </div>
        )}
      </div>

      <p className="flex h-11 shrink-0 items-center border-t border-line px-3 text-xs text-mute">
        판단 완료 시 목록에서 제외됩니다.
      </p>
    </aside>
  )
}

export default PendingEventPanel
