import { useMemo, type RefObject } from 'react'
import type { InfiniteEventList } from '../../hooks/useInfiniteEventList.ts'
import { computeBundles, toSegments } from '../../lib/eventBundles.ts'
import type { EventListItem } from '../../types/event.ts'
import { GROUP_STYLE, type GroupTone } from '../events/groupStyle.ts'
import LoadMoreSentinel from '../events/LoadMoreSentinel.tsx'
import BundleBracket from './BundleBracket.tsx'
import EventCard from './EventCard.tsx'

export interface CardSelectionProps {
  selectedId: string | null
  /** 선택한 이벤트의 카메라. 다른 카메라 카드는 체크할 수 없다 */
  selectedCameraId: string | null
  checkedIds: ReadonlySet<string>
  onSelect: (eventId: string) => void
  onToggleCheck: (eventId: string) => void
}

interface PendingEventGroupProps extends CardSelectionProps {
  list: InfiniteEventList
  title: string
  tone: GroupTone
  /** 다음 페이지를 부를 기준 스크롤 상자 (오른쪽 패널) */
  scrollRef: RefObject<HTMLDivElement | null>
}

// 처리할 이벤트 그룹 (화면설계서 W-01 #6·#7, 3.4 그룹·묶음 규칙)
// 제목 줄은 W-02와 같은 구조(색 네모, 그룹 색 제목, 건수 배지)이고 배경은 없다. 패널 폭에 맞춰 제목만 15px
// 비어 있으면 그리지 않는다 (두 그룹이 모두 비었을 때의 안내는 패널이 보여 준다)
function PendingEventGroup({
  list,
  title,
  tone,
  scrollRef,
  selectedId,
  selectedCameraId,
  checkedIds,
  onSelect,
  onToggleCheck,
}: PendingEventGroupProps) {
  const bundles = useMemo(() => computeBundles(list.items), [list.items])

  if (list.isSuccess && list.items.length === 0) return null

  const style = GROUP_STYLE[tone]
  const renderCard = (item: EventListItem, inBundle = false) => (
    <EventCard
      key={item.event_id}
      item={item}
      selected={item.event_id === selectedId}
      checked={checkedIds.has(item.event_id)}
      checkDisabled={selectedCameraId != null && item.camera_id !== selectedCameraId}
      onSelect={onSelect}
      onToggleCheck={onToggleCheck}
      inBundle={inBundle}
    />
  )

  return (
    <section className="flex flex-col gap-2.5">
      <h3 className="flex items-center gap-2">
        <span aria-hidden className={`size-2.5 shrink-0 rounded-[2px] ${style.marker}`} />
        <span className={`text-[15px] font-bold ${style.title}`}>{title}</span>
        {list.total != null && (
          <span className={`min-w-6 rounded-full px-2 text-center text-[13px] ${style.badge}`}>
            {list.total}
          </span>
        )}
      </h3>

      {list.isPending ? (
        <p className="text-sm text-mute">불러오는 중입니다.</p>
      ) : list.isError && list.items.length === 0 ? (
        <div className="flex items-center gap-3 text-sm">
          <span className="text-red">목록을 불러오지 못했습니다.</span>
          <button
            type="button"
            onClick={() => list.refetch()}
            className="rounded border border-line2 px-2.5 py-1 text-xs text-ivory hover:bg-line"
          >
            다시 시도
          </button>
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          {toSegments(list.items, bundles).map((seg) =>
            seg.kind === 'item' ? (
              renderCard(seg.item)
            ) : (
              <BundleBracket
                key={`bundle-${seg.bundle.eventIds[0]}`}
                count={seg.items.length}
                cameraId={seg.bundle.cameraId}
              >
                {seg.items.map((item) => renderCard(item, true))}
              </BundleBracket>
            ),
          )}
          <LoadMoreSentinel
            rootRef={scrollRef}
            hasNextPage={list.hasNextPage}
            isFetchingNextPage={list.isFetchingNextPage}
            isFetchNextPageError={list.isFetchNextPageError}
            fetchNextPage={() => void list.fetchNextPage()}
          />
        </div>
      )}
    </section>
  )
}

export default PendingEventGroup
