import { useEffect, useId, useRef } from 'react'
import {
  dispatchRecommendation,
  stateDisplay,
  typeLabel,
  typeTextClass,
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
// - 출동 권고: 카드 테두리를 빨강으로(화면설계서 W-01 #8). 불필요·해당 없음은 표시하지 않는다
//   선택한 카드는 선택 테두리(ivory)가 우선한다. 출동 권고는 선택 영역의 VLM 판정 칸에 글자로 보인다
// - 카드를 누르거나 Enter·Space로 선택, 체크박스는 체크만 바꾼다
// - 접근성(#210, WCAG 4.1.2·2.5.8): 버튼 안에 체크박스를 넣지 않는다. 카드 전체를 덮는 선택 버튼과 체크박스를 형제로 두고
//   (카메라 타일과 같은 방식) 내용은 버튼 위에 그리되 누름은 버튼으로 통과시킨다. 버튼 이름은 체크박스를 뺀 카드 글자
//   체크박스는 보이는 네모 16px 그대로, 누르는 영역만 24px
// 카드는 대괄호 여백(왼쪽 12px)을 묶음 여부와 관계없이 모두 두어 시작 위치를 맞춘다
// (세로선 0~1px, 가로 틱 0~8px, 카드까지 4px)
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
  const nameId = useId()

  // ↑/↓로 선택이 바뀌면 패널 안에서 보이게 스크롤
  useEffect(() => {
    if (selected) cardRef.current?.scrollIntoView({ block: 'nearest' })
  }, [selected])

  return (
    // data-event-id: 그룹 스크롤 위치 유지에서 기준 카드를 찾는 데 쓴다
    <div className="relative pl-3" data-event-id={item.event_id}>
      {inBundle && (
        // 묶음 대괄호 가로 틱 (세로선은 BundleBracket이 그림). 선 1px, 반투명 ivory(50%) (W-02는 2px ivory)
        <span
          aria-hidden
          className="pointer-events-none absolute top-1/2 left-0 h-px w-2 bg-ivory/50"
        />
      )}
      {/* 높이 72px 고정: BundleBracket의 세로선 위치(top 36px · bottom 35px)가 이 값을 기준으로 한다 */}
      <div
        ref={cardRef}
        // 선택 테두리: ivory 2px = border 1px + 안쪽 shadow 1px. 선택하지 않은 출동 권고 카드는 red 1px
        // 포커스 테두리는 선택 버튼이 키보드 포커스를 받았을 때 카드 바깥에 그린다
        className={`relative flex h-[72px] flex-col justify-center gap-2 rounded-lg border px-3 has-[>button:focus-visible]:outline-2 has-[>button:focus-visible]:outline-offset-2 has-[>button:focus-visible]:outline-ivory ${
          selected
            ? 'border-ivory bg-line shadow-[inset_0_0_0_1px_var(--color-ivory)]'
            : `${recommended ? 'border-red' : 'border-line2'} bg-raised has-[>button:hover]:bg-line`
        }`}
      >
        <button
          type="button"
          aria-pressed={selected}
          aria-labelledby={`${nameId}-cam ${nameId}-id ${nameId}-time ${nameId}-sub`}
          onClick={() => onSelect(item.event_id)}
          className="absolute inset-0 cursor-pointer rounded-lg focus-visible:outline-none"
        />
        {/* 내용은 버튼 위에 그리고 누름은 아래 버튼으로 통과시킨다. 체크박스만 직접 받는다 */}
        <div className="pointer-events-none relative flex min-w-0 items-center gap-2.5">
          <label
            title={checkDisabled ? '다른 카메라의 이벤트는 함께 처리할 수 없습니다.' : undefined}
            className={`pointer-events-auto -m-1 flex size-6 shrink-0 items-center justify-center ${
              checkDisabled ? 'cursor-not-allowed' : 'cursor-pointer'
            }`}
          >
            <input
              type="checkbox"
              checked={checked}
              disabled={checkDisabled}
              onChange={() => onToggleCheck(item.event_id)}
              aria-label={`${cameraName} ${typeLabel(item.type)} ${startedAt} 함께 처리`}
              className="size-4 cursor-[inherit] accent-ivory disabled:opacity-40"
            />
          </label>
          <span id={`${nameId}-cam`} className="truncate text-sm font-bold text-ivory">{cameraName}</span>
          <span id={`${nameId}-id`} className="shrink-0 text-xs text-mute">{item.camera_id}</span>
          <span id={`${nameId}-time`} className="ml-auto shrink-0 text-xs text-mute">{startedAt}</span>
        </div>
        <div id={`${nameId}-sub`} className="pointer-events-none relative flex min-w-0 items-center gap-2 pl-[26px]">
          <span className={`shrink-0 text-sm ${typeTextClass(item)}`}>
            {typeLabel(item.type)}
          </span>{' '}
          {/* 버튼 이름에 쓰이는 줄이라 칩 사이에 공백 글자를 둔다(화면에는 gap만 보임) */}
          {/* 출동 권고는 테두리 색으로만 보이므로 화면 읽기 프로그램용 글자를 둔다 */}
          {recommended && <span className="sr-only">출동 권고 </span>}
          {/* 오른쪽 끝 묶음: 상태 칩 → VLM 칩 */}
          <div className="ml-auto flex shrink-0 items-center gap-2">
            {/* 카드마다 칩이 같은 세로줄에 오도록 폭 고정: 상태는 "진행 중", VLM은 "VLM 판정 실패" 기준 */}
            <StatusChip label={state.label} tone={state.tone} width="sm" />{' '}
            <StatusChip label={vlm.label} tone={vlm.tone} width="lg" />
          </div>
        </div>
      </div>
    </div>
  )
}

export default EventCard
