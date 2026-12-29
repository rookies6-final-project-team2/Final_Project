import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import {
  hasRecommendationMismatch,
  queueReviewText,
  queueStatusDisplay,
  queueVlmText,
  type QueueOutcome,
} from '../../lib/labelReview.ts'
import { typeLabel } from '../../lib/eventDisplay.ts'
import { formatKst } from '../../lib/time.ts'
import type { EventListItem } from '../../types/event.ts'
import StatusChip from '../StatusChip.tsx'

interface LabelQueueProps {
  items: EventListItem[]
  outcomes: Record<string, QueueOutcome>
  /** 지금 보는 항목 위치. 다 돌았으면 null */
  currentIndex: number | null
  onSelect: (index: number) => void
  /** 목록 맨 아래(스크롤 안)에 둘 내용. 남은 이벤트가 있을 때 [더 불러오기] */
  footer?: ReactNode
}

// 검토 대기열 (화면설계서 W-05 #3, Figma "W-05_라벨 검토")
// 행: "발생 시각" / "카메라 · 종류" / "VLM 결과 · 관제 판단" / 배회·쓰러짐의 권고와 판단이 다르면 "권고·판단 불일치"
// 오른쪽 상태: ✓ 사람 / 오탐 / 검토 중은 칩, 미입력은 글자. 입력 건수는 진행률에만 둔다(12/17 팀 결정)
// 행을 누르면 그 항목으로 옮긴다. 지금 항목이 바뀌면 보이는 곳으로 스크롤한다
// 머리줄 숫자는 지금까지 받은 건수(전체 미입력 건수는 진행률). 남은 이벤트가 있으면 목록 맨 아래에 [더 불러오기]
// 목록 높이는 가운데 열 높이를 따르고, 넘치면 상자 안에서 스크롤한다(감싼 칸이 높이를 정하도록 absolute)
// 키보드: 대기열은 Tab 정지점 하나(지금 항목 행)만 두고 ↑↓·Home·End로 행 사이 포커스를 옮긴다. Enter·Space로 그 항목을 연다
// 행마다 Tab이 멈추면 500건일 때 입력 패널까지 Tab 500번이 필요해서다(WCAG 2.1.1·2.4.3, #210)
function LabelQueue({ items, outcomes, currentIndex, onSelect, footer }: LabelQueueProps) {
  const listRef = useRef<HTMLOListElement>(null)
  const currentRef = useRef<HTMLButtonElement>(null)
  // Tab으로 들어오는 행. 지금 항목이 바뀌면 그 행으로 맞춘다(렌더 중에 맞춤)
  const [focusIndex, setFocusIndex] = useState(currentIndex ?? 0)
  const [prevCurrent, setPrevCurrent] = useState(currentIndex)
  if (currentIndex !== prevCurrent) {
    setPrevCurrent(currentIndex)
    if (currentIndex != null) setFocusIndex(currentIndex)
  }
  const tabIndexRow = Math.min(focusIndex, Math.max(items.length - 1, 0))

  // scrollIntoView는 창까지 함께 스크롤하므로 목록 상자만 움직인다
  const scrollRowIntoList = (row: HTMLElement | null) => {
    const list = listRef.current
    if (list == null || row == null) return
    const top = row.offsetTop - list.offsetTop
    const bottom = top + row.offsetHeight
    if (top < list.scrollTop) list.scrollTop = top
    else if (bottom > list.scrollTop + list.clientHeight) list.scrollTop = bottom - list.clientHeight
  }
  useEffect(() => {
    scrollRowIntoList(currentRef.current)
  }, [currentIndex])

  const rowButton = (index: number) =>
    listRef.current?.querySelector<HTMLButtonElement>(`[data-row="${index}"]`) ?? null

  const onListKeyDown = (e: KeyboardEvent<HTMLOListElement>) => {
    const from = Number((e.target as HTMLElement).dataset.row)
    if (!Number.isInteger(from) || e.altKey || e.ctrlKey || e.metaKey) return
    let to: number | null = null
    if (e.key === 'ArrowDown') to = Math.min(from + 1, items.length - 1)
    else if (e.key === 'ArrowUp') to = Math.max(from - 1, 0)
    else if (e.key === 'Home') to = 0
    else if (e.key === 'End') to = items.length - 1
    if (to == null) return
    e.preventDefault()
    setFocusIndex(to)
    const row = rowButton(to)
    row?.focus({ preventScroll: true })
    scrollRowIntoList(row)
  }

  return (
    <section aria-labelledby="label-queue-title" className="relative min-h-[480px] rounded-xl border border-line2 bg-panel">
      <div className="absolute inset-0 flex flex-col">
        <div className="flex items-center gap-2 border-b border-line px-4 py-3.5">
          <h2 id="label-queue-title" className="text-sm font-bold text-ivory">
            검토 대기열
          </h2>
          <span className="min-w-5 rounded-full bg-raised px-1.5 text-center text-xs text-ivory tabular-nums">
            {items.length}
          </span>
        </div>
        <ol ref={listRef} onKeyDown={onListKeyDown} className="scroll-thin min-h-0 flex-1 overflow-y-auto">
          {items.map((item, index) => {
            const current = index === currentIndex
            const outcome = outcomes[item.event_id]
            const status = queueStatusDisplay(outcome, current)
            return (
              <li key={item.event_id} className="border-b border-line last:border-b-0">
                <button
                  ref={current ? currentRef : undefined}
                  type="button"
                  data-row={index}
                  tabIndex={index === tabIndexRow ? 0 : -1}
                  onFocus={() => setFocusIndex(index)}
                  aria-current={current ? 'true' : undefined}
                  onClick={() => onSelect(index)}
                  // 포커스 테두리는 안쪽에 그린다(목록 상자가 스크롤 영역이라 바깥 테두리는 잘린다)
                  className={`flex w-full flex-col gap-1 border-l-2 py-2.5 pr-3.5 pl-3.5 text-left focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ivory ${
                    current ? 'border-ivory bg-raised' : 'border-transparent hover:bg-raised/60'
                  }`}
                >
                  <span className="flex w-full items-center gap-2">
                    <span className="min-w-0 flex-1 text-[13px] font-bold whitespace-nowrap text-ivory tabular-nums">
                      {formatKst(item.started_at)}
                    </span>
                    {outcome == null && !current ? (
                      <span className="shrink-0 text-xs text-mute">{status.label}</span>
                    ) : (
                      <span className="shrink-0">
                        <StatusChip label={status.label} tone={status.tone} />
                      </span>
                    )}
                  </span>
                  {/* 1280px에서도 카메라명이 보이도록 둘째 줄에 둔다(#263). 그래도 길면 카메라명만 줄이고 종류는 항상 보인다(#210) */}
                  <span className="flex w-full items-baseline gap-1 text-[13px] whitespace-nowrap text-mute">
                    <span title={item.camera_name ?? item.camera_id} className="min-w-0 truncate">
                      {item.camera_name ?? item.camera_id}
                    </span>{' '}
                    <span className="shrink-0">· {typeLabel(item.type)}</span>
                  </span>
                  <span className="truncate text-xs text-faint">
                    {queueVlmText(item)} · {queueReviewText(item)}
                  </span>
                  {hasRecommendationMismatch(item) && (
                    <span className="text-xs font-bold text-amber">권고·판단 불일치</span>
                  )}
                </button>
              </li>
            )
          })}
          {footer != null && <li className="flex justify-center px-4 py-4">{footer}</li>}
        </ol>
      </div>
    </section>
  )
}

export default LabelQueue
