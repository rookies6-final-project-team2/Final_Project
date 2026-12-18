import { useCallback, useId, useLayoutEffect, useMemo, useRef } from 'react'
import type { InfiniteEventList } from '../../hooks/useInfiniteEventList.ts'
import { computeBundles, toSegments } from '../../lib/eventBundles.ts'
import type { EventListItem } from '../../types/event.ts'
import { GROUP_STYLE, type GroupTone } from '../events/groupStyle.ts'
import LoadMoreSentinel from '../events/LoadMoreSentinel.tsx'
import Chevron from '../Chevron.tsx'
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
  /** 이 그룹에 이벤트가 없을 때 안내 */
  emptyText: string
  /** 접혀 있으면 제목 줄만 그린다 */
  collapsed: boolean
  onToggleCollapsed: () => void
  /** 패널 안에서 이 그룹이 차지할 높이 (flex 클래스, 패널이 정한다) */
  sizeClass: string
}

// 처리할 이벤트 그룹 (화면설계서 W-01 #6·#7, 3.4 그룹·묶음 규칙)
// 제목 줄은 W-02와 같은 구조(색 네모, 그룹 색 제목, 건수 배지)이고 배경은 없다. 패널 폭에 맞춰 제목만 15px
// 제목 줄은 위에 고정하고 카드 목록만 그룹 안에서 세로 스크롤한다
// 비어 있으면 제목 줄과 안내 한 줄만 둔다 (두 그룹이 모두 비었을 때의 안내는 패널이 보여 준다)
// 제목 줄 전체가 접기·펼치기 버튼(W-02 판단 완료 그룹과 같은 모양). 접어도 이름·건수는 보이고, 새 이벤트가 와도 펼치지 않는다
// 스크롤 위치 유지: 맨 위가 아닐 때 새 이벤트가 위에 끼어들면 보고 있던 카드가 같은 자리에 있도록 scrollTop을 보정한다
// (CSS 스크롤 고정(overflow-anchor)은 Safari에서 동작하지 않아 직접 처리하고, 이중 보정을 막으려고 끈다)
function PendingEventGroup({
  list,
  title,
  tone,
  emptyText,
  collapsed,
  onToggleCollapsed,
  sizeClass,
  selectedId,
  selectedCameraId,
  checkedIds,
  onSelect,
  onToggleCheck,
}: PendingEventGroupProps) {
  const bundles = useMemo(() => computeBundles(list.items), [list.items])
  const scrollRef = useRef<HTMLDivElement>(null)
  // 스크롤 상자 맨 위에 걸친 카드와 상자 위쪽에서의 거리
  const anchorRef = useRef<{ eventId: string; offset: number } | null>(null)

  const recordAnchor = useCallback(() => {
    const box = scrollRef.current
    anchorRef.current = null
    // 맨 위에 있을 때는 붙잡지 않는다: 새 이벤트가 위에 그대로 보이게 둔다
    if (box == null || box.scrollTop <= 0) return
    const boxTop = box.getBoundingClientRect().top
    for (const el of box.querySelectorAll<HTMLElement>('[data-event-id]')) {
      const rect = el.getBoundingClientRect()
      if (rect.bottom > boxTop) {
        anchorRef.current = { eventId: el.dataset.eventId ?? '', offset: rect.top - boxTop }
        return
      }
    }
  }, [])

  // 목록이 바뀐 뒤 그리기 전에, 붙잡아 둔 카드가 움직인 만큼 되돌린다
  useLayoutEffect(() => {
    const box = scrollRef.current
    const anchor = anchorRef.current
    // 맨 위면 보정하지 않는다 (스크롤 이벤트보다 목록 갱신이 먼저 와도 맨 위에서는 새 이벤트를 보여 준다)
    if (box != null && anchor != null && box.scrollTop > 0) {
      const el = box.querySelector<HTMLElement>(`[data-event-id="${CSS.escape(anchor.eventId)}"]`)
      if (el != null) {
        const moved = el.getBoundingClientRect().top - box.getBoundingClientRect().top - anchor.offset
        if (moved !== 0) box.scrollTop += moved
      }
    }
    recordAnchor()
  }, [list.items, recordAnchor])

  const isEmpty = list.isSuccess && list.items.length === 0
  // aria-controls는 대상 영역(빈 상태 문구 또는 목록)이 그려졌을 때만 건다. 불러오는 중·오류 문구에는 id가 없다(#210)
  const bodyShown =
    !collapsed && (isEmpty || (!list.isPending && !(list.isError && list.items.length === 0)))
  const bodyId = useId()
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
    <section className={`flex min-h-0 flex-col gap-2.5 ${sizeClass}`}>
      <h3 className="shrink-0 px-3">
        <button
          type="button"
          aria-expanded={!collapsed}
          aria-controls={bodyShown ? bodyId : undefined}
          onClick={onToggleCollapsed}
          className="group flex w-full cursor-pointer items-center gap-2 rounded text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ivory"
        >
          <span aria-hidden className={`size-2.5 shrink-0 rounded-[2px] ${style.marker}`} />
          <span className={`text-[15px] font-bold ${style.title}`}>{title}</span>
          {list.total != null && (
            <span className={`min-w-6 rounded-full px-2 text-center text-[13px] ${style.badge}`}>
              {list.total}
            </span>
          )}
          {/* 펼치기는 아래, 접기는 위 방향 (W-02 판단 완료 그룹과 같음) */}
          <span className="ml-auto inline-flex items-center gap-1 text-[13px] text-ivory/75 group-hover:text-ivory">
            {collapsed ? '펼치기' : '접기'}
            <Chevron open={!collapsed} colorClass="text-current" />
          </span>
        </button>
      </h3>

      {collapsed ? null : isEmpty ? (
        // TODO(임시 문구, #85): 그룹별 빈 상태 문구는 문서에 없음
        <p id={bodyId} className="shrink-0 px-3 text-sm text-mute">
          {emptyText}
        </p>
      ) : list.isPending ? (
        <p className="shrink-0 px-3 text-sm text-mute">불러오는 중입니다.</p>
      ) : list.isError && list.items.length === 0 ? (
        <div className="flex shrink-0 items-center gap-3 px-3 text-sm">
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
        // 위아래 4px: 선택 카드의 포커스 테두리(바깥 2px + 간격 2px)가 스크롤 상자에 잘리지 않게
        <div
          id={bodyId}
          ref={scrollRef}
          onScroll={recordAnchor}
          className="scroll-thin flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto px-3 py-1 [overflow-anchor:none]"
        >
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
