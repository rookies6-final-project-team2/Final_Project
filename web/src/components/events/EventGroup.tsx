import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from 'react'
import type { InfiniteEventList } from '../../hooks/useInfiniteEventList.ts'
import { computeBundles, type EventBundle } from '../../lib/eventBundles.ts'
import type { EventListItem } from '../../types/event.ts'
import { EVENT_ROW_HEIGHT_PX } from './eventColumns.ts'
import Chevron from '../Chevron.tsx'
import EventRow, { type RowBundle } from './EventRow.tsx'
import EventTableHeader from './EventTableHeader.tsx'
import LoadMoreSentinel from './LoadMoreSentinel.tsx'

export type GroupTone = 'red' | 'amber' | 'neutral'

/**
 * 그룹 색. 상자 밖 제목 줄의 색 네모·제목 글자·건수 배지에만 쓰고, 한곳에서 관리한다
 * 판단 완료(neutral)는 mute 제목, raised 배지 + mute 숫자
 */
const GROUP_STYLE: Record<GroupTone, { marker: string; title: string; badge: string }> = {
  red: { marker: 'bg-red', title: 'text-red', badge: 'bg-red/15 text-red' },
  amber: { marker: 'bg-amber', title: 'text-amber', badge: 'bg-amber/15 text-amber' },
  neutral: { marker: 'bg-faint', title: 'text-mute', badge: 'bg-raised text-mute' },
}

interface EventGroupProps {
  list: InfiniteEventList
  /** 없으면 제목 줄 없이 열 이름 줄부터 그린다 (판단 완료 탭) */
  title?: string
  /** 제목 줄 색 네모의 색 */
  tone?: GroupTone
  /** 같은 카메라 동시 발생 묶음을 행 왼쪽 대괄호로 표시 (화면설계서 W-02 #7, 3.4). 판단 대기 그룹만 */
  bundles?: boolean
  /**
   * 한 번에 보일 행 수. 넘으면 그룹 상자 안에서 세로 스크롤하고, 다음 페이지도 상자 끝에서 부른다
   * 없으면 높이 제한 없이 페이지 스크롤
   */
  maxRows?: number
  /** LOW 행 요약 앞에 "오탐 의심" 글자 (판단 완료 탭) */
  markLowPriority?: boolean
  /** 접기 가능한 그룹이면 현재 펼침 여부와 토글 */
  collapsible?: { expanded: boolean; onToggle: () => void }
}

type Segment =
  | { kind: 'row'; item: EventListItem }
  | { kind: 'bundle'; bundle: EventBundle; items: EventListItem[] }

/** 행 목록을 묶음 단위로 나눈다. 묶음이 없으면 모두 단일 행 */
function toSegments(items: EventListItem[], bundles: EventBundle[]): Segment[] {
  const segments: Segment[] = []
  let i = 0
  for (const bundle of bundles) {
    for (; i < bundle.start; i++) segments.push({ kind: 'row', item: items[i] })
    segments.push({
      kind: 'bundle',
      bundle,
      items: items.slice(bundle.start, bundle.end + 1),
    })
    i = bundle.end + 1
  }
  for (; i < items.length; i++) segments.push({ kind: 'row', item: items[i] })
  return segments
}

// 이벤트 그룹 상자 (화면설계서 W-02 #5·#7·#14, 3.4 그룹·묶음 규칙)
// 제목 줄(h2)은 상자 바로 위에 두고, 상자 안에는 열 이름 줄 → 행만 둔다
// 열 이름 줄은 스크롤 영역 밖에 고정. 접기 가능한 그룹은 접으면 제목 줄만 남는다
function EventGroup({
  list,
  title,
  tone = 'neutral',
  bundles: showBundles = false,
  maxRows,
  markLowPriority = false,
  collapsible,
}: EventGroupProps) {
  const expanded = collapsible ? collapsible.expanded : true
  const bundles = useMemo(
    () => (showBundles ? computeBundles(list.items) : []),
    [showBundles, list.items],
  )

  const headerContent = title ? (
    <>
      <span aria-hidden className={`size-2.5 shrink-0 rounded-[2px] ${GROUP_STYLE[tone].marker}`} />
      <span className={`text-[17px] font-bold ${GROUP_STYLE[tone].title}`}>{title}</span>
      {list.total != null && (
        <span
          className={`min-w-6 rounded-full px-2 text-center text-[13px] ${GROUP_STYLE[tone].badge}`}
        >
          {list.total}
        </span>
      )}
    </>
  ) : null

  // 상자: 페이지 배경(night)보다 한 톤 밝은 raised + line2 테두리
  // overflow-hidden rounded-lg가 맨 위 열 이름 줄 배경을 둥근 모서리대로 잘라 준다
  const box = expanded && (
    <div className="overflow-hidden rounded-lg border border-line2 bg-raised">
      <EventTableHeader />
      <GroupBody
        list={list}
        bundles={bundles}
        markLowPriority={markLowPriority}
        maxRows={maxRows}
      />
    </div>
  )

  // 판단 완료 탭: 제목 줄 없이 상자만
  if (!headerContent) return <section>{box}</section>

  // 제목 줄과 상자 사이 10px. 제목 줄은 배경·테두리 없음
  return (
    <section className="flex flex-col gap-2.5">
      {collapsible ? (
        <h2>
          <button
            type="button"
            aria-expanded={expanded}
            onClick={collapsible.onToggle}
            className="group flex w-full cursor-pointer items-center gap-2 text-left"
          >
            {headerContent}
            {/* 펼치기는 아래, 접기는 위 방향. 글자·아이콘 세로 가운데 맞춤 */}
            <span className="ml-auto inline-flex items-center gap-1 text-[13px] text-ivory/75 group-hover:text-ivory">
              {expanded ? '접기' : '펼치기'}
              <Chevron open={expanded} colorClass="text-current" />
            </span>
          </button>
        </h2>
      ) : (
        <h2 className="flex items-center gap-2">{headerContent}</h2>
      )}
      {box}
    </section>
  )
}

function GroupBody({
  list,
  bundles,
  markLowPriority,
  maxRows,
}: {
  list: InfiniteEventList
  bundles: EventBundle[]
  markLowPriority: boolean
  maxRows: number | undefined
}) {
  const scrollRef = useRef<HTMLDivElement>(null)

  if (list.isPending) {
    return <p className="px-3.5 py-3 text-sm text-mute">불러오는 중입니다.</p>
  }

  if (list.isError && list.items.length === 0) {
    return (
      <div className="flex items-center gap-3 px-3.5 py-3 text-sm">
        <span className="text-red">목록을 불러오지 못했습니다.</span>
        <button
          type="button"
          onClick={() => list.refetch()}
          className="rounded border border-line2 px-2.5 py-1 text-xs text-ivory hover:bg-line"
        >
          다시 시도
        </button>
      </div>
    )
  }

  if (list.items.length === 0) {
    return <p className="px-3.5 py-3 text-sm text-mute">이벤트가 없습니다.</p>
  }

  const renderRow = (
    item: EventListItem,
    bundle?: RowBundle,
  ) => (
    <EventRow
      key={item.event_id}
      item={item}
      markLowPriority={markLowPriority}
      bundle={bundle}
    />
  )

  const bounded = maxRows != null

  const rows = (
    <>
      {toSegments(list.items, bundles).map((seg) =>
        seg.kind === 'row' ? (
          renderRow(seg.item)
        ) : (
          // 같은 카메라 동시 발생 묶음 (목록에서는 묶음 선택·출동 기능 없음)
          // 행 왼쪽 대괄호(┌ ├ └)로만 표시하고 건수는 aria-label로 전달해 행의 위치·높이를 바꾸지 않는다
          <div
            key={`bundle-${seg.bundle.eventIds[0]}`}
            role="group"
            aria-label={`연쇄 ${seg.items.length}건 · ${seg.bundle.cameraId}`}
          >
            {seg.items.map((item, i) =>
              renderRow(item, {
                first: i === 0,
                last: i === seg.items.length - 1,
                atTop: seg.bundle.start === 0,
              }),
            )}
          </div>
        ),
      )}
      <LoadMoreSentinel
        rootRef={bounded ? scrollRef : undefined}
        hasNextPage={list.hasNextPage}
        isFetchingNextPage={list.isFetchingNextPage}
        isFetchNextPageError={list.isFetchNextPageError}
        fetchNextPage={() => void list.fetchNextPage()}
      />
    </>
  )

  // 높이 제한 그룹: 행 maxRows개 높이까지 보이고 상자 안에서 스크롤
  // 제한 없는 그룹: 스크롤바 자리만 확보해 열 이름 줄·다른 그룹과 열 위치를 맞춘다
  return bounded ? (
    <FadingScrollBox scrollRef={scrollRef} maxHeight={maxRows * EVENT_ROW_HEIGHT_PX}>
      {rows}
    </FadingScrollBox>
  ) : (
    <div className="event-grid-gutter">{rows}</div>
  )
}

/**
 * 세로 스크롤 상자. 아래에 행이 더 있으면 맨 아래에 그라데이션을 덮어 "더 있음"을 보여 주고,
 * 끝까지 스크롤하면 숨긴다. 그라데이션은 클릭을 막지 않는다
 */
function FadingScrollBox({
  scrollRef,
  maxHeight,
  children,
}: {
  scrollRef: RefObject<HTMLDivElement | null>
  maxHeight: number
  children: ReactNode
}) {
  const contentRef = useRef<HTMLDivElement>(null)
  const [hasMore, setHasMore] = useState(false)

  const check = () => {
    const el = scrollRef.current
    if (!el) return
    setHasMore(el.scrollTop + el.clientHeight < el.scrollHeight - 1)
  }

  // 행이 늘거나 줄면(다음 페이지, 새 조회) 다시 계산. 관찰 시작 때도 한 번 불린다
  useEffect(() => {
    const content = contentRef.current
    const el = scrollRef.current
    if (!content || !el) return
    const observer = new ResizeObserver(() =>
      setHasMore(el.scrollTop + el.clientHeight < el.scrollHeight - 1),
    )
    observer.observe(content)
    return () => observer.disconnect()
  }, [scrollRef])

  return (
    <div className="relative">
      <div
        ref={scrollRef}
        onScroll={check}
        className="event-scroll-box"
        style={{ maxHeight }}
      >
        <div ref={contentRef}>{children}</div>
      </div>
      {hasMore && (
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-0 bottom-0 h-[30px] bg-linear-to-t from-raised to-transparent"
        />
      )}
    </div>
  )
}

export default EventGroup
