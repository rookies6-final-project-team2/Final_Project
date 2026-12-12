import { useEffect, useRef, type KeyboardEvent } from 'react'
import {
  dispatchRecommendation,
  stateDisplay,
  typeLabel,
  vlmStatusDisplay,
} from '../../lib/eventDisplay.ts'
import { formatKst } from '../../lib/time.ts'
import type { EventListItem } from '../../types/event.ts'
import StatusChip from '../StatusChip.tsx'

interface EventCardProps {
  item: EventListItem
  /** 지금 선택한 이벤트 (ivory 테두리, Figma 디자인 v0.3) */
  selected: boolean
  checked: boolean
  /** 선택한 이벤트와 다른 카메라라 함께 체크할 수 없음 (화면설계서 3.4) */
  checkDisabled: boolean
  onSelect: (eventId: string) => void
  onToggleCheck: (eventId: string) => void
  /** 묶음 안 카드면 대괄호 가로 틱을 그린다 */
  inBundle?: boolean
}

// 처리할 이벤트 카드 (화면설계서 W-01 #8, 디자인은 W-02 원칙)
// - 오탐 의심 그룹 카드도 흐리게 하지 않는다 (그룹은 제목 색으로만 구분)
// - 출동 권고: 왼쪽 빨간 선 + 빨간 굵은 글자. 불필요·해당 없음은 표시하지 않는다
// - 카드를 누르거나 Enter·Space로 선택, 체크박스는 체크만 바꾼다
// 카드는 대괄호 여백(왼쪽 12px)을 묶음 여부와 관계없이 모두 두어 시작 위치를 맞춘다
// (세로선 0~2px, 가로 틱 0~8px, 카드까지 4px)
function EventCard({
  item,
  selected,
  checked,
  checkDisabled,
  onSelect,
  onToggleCheck,
  inBundle = false,
}: EventCardProps) {
  const cardRef = useRef<HTMLDivElement>(null)
  const cameraName = item.camera_name ?? item.camera_id
  const recommended = dispatchRecommendation(item) === 'needed'
  const state = stateDisplay(item.ended_at)
  const vlm = vlmStatusDisplay(item)
  const startedAt = formatKst(item.started_at)

  // ↑/↓로 선택이 바뀌면 패널 안에서 보이게 스크롤
  useEffect(() => {
    if (selected) cardRef.current?.scrollIntoView({ block: 'nearest' })
  }, [selected])

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.target !== e.currentTarget) return
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault()
      onSelect(item.event_id)
    }
  }

  // 출동 권고 왼쪽 빨간 선과 선택 테두리(ivory 2px = border 1px + 안쪽 1px)를 함께 쓸 수 있게 shadow를 합친다
  // 색은 테마 토큰 변수로만 쓴다
  const shadow = [
    recommended ? 'inset 2px 0 0 var(--color-red)' : null,
    selected ? 'inset 0 0 0 1px var(--color-ivory)' : null,
  ].filter(Boolean)

  return (
    <div className="relative pl-3">
      {inBundle && (
        // 묶음 대괄호 가로 틱 (세로선은 BundleBracket이 그림). 선 2px, ivory는 W-02와 같다
        <span
          aria-hidden
          className="pointer-events-none absolute top-[calc(50%-1px)] left-0 h-[2px] w-2 bg-ivory"
        />
      )}
      {/* 높이 72px 고정: BundleBracket의 세로선 위치(top·bottom 35px)가 이 값을 기준으로 한다 */}
      <div
        ref={cardRef}
        role="button"
        tabIndex={0}
        aria-pressed={selected}
        onClick={() => onSelect(item.event_id)}
        onKeyDown={onKeyDown}
        style={shadow.length ? { boxShadow: shadow.join(', ') } : undefined}
        className={`flex h-[72px] cursor-pointer flex-col justify-center gap-2 rounded-lg border px-3 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ivory ${
          selected ? 'border-ivory bg-line' : 'border-line2 bg-raised hover:bg-line'
        }`}
      >
        <div className="flex min-w-0 items-center gap-2.5">
          <input
            type="checkbox"
            checked={checked}
            disabled={checkDisabled}
            onClick={(e) => e.stopPropagation()}
            onChange={() => onToggleCheck(item.event_id)}
            aria-label={`${cameraName} ${typeLabel(item.type)} ${startedAt} 함께 처리`}
            title={checkDisabled ? '다른 카메라의 이벤트는 함께 처리할 수 없습니다.' : undefined}
            className="size-4 shrink-0 cursor-pointer accent-ivory disabled:cursor-not-allowed disabled:opacity-40"
          />
          <span className="truncate text-sm font-bold text-ivory">{cameraName}</span>
          <span className="shrink-0 text-xs text-mute">{item.camera_id}</span>
          <span className="ml-auto shrink-0 text-xs text-mute">{startedAt}</span>
        </div>
        <div className="flex min-w-0 items-center gap-2 pl-[26px]">
          <span className="shrink-0 text-sm font-semibold text-ivory">{typeLabel(item.type)}</span>
          <StatusChip label={state.label} tone={state.tone} />
          <StatusChip label={vlm.label} tone={vlm.tone} />
          {recommended && (
            <span className="ml-auto shrink-0 text-xs font-bold text-red">출동 권고</span>
          )}
        </div>
      </div>
    </div>
  )
}

export default EventCard
