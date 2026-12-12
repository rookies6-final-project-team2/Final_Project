import { useNavigate } from 'react-router'
import { stateDisplay, typeLabel } from '../../lib/eventDisplay.ts'
import { formatKstTime } from '../../lib/time.ts'
import type { EventListItem } from '../../types/event.ts'
import StatusChip from '../StatusChip.tsx'

interface SelectedEventHeaderProps {
  event: EventListItem
  hasPrev: boolean
  hasNext: boolean
  onMove: (delta: 1 | -1) => void
}

const moveButtonClass =
  'flex size-7 items-center justify-center rounded border border-line2 text-sm text-ivory hover:bg-line disabled:cursor-not-allowed disabled:opacity-40'

// 선택한 이벤트 정보 줄 (화면설계서 W-01 #10·#11·#12, Figma 디자인 v0.3). 영상 패널 머리줄 자리에 들어간다
// 유형 칩, "카메라명 · ROI명", 발생 시각 · 진행 상태 / ↑↓ 이벤트 이동 / [상세 보기]
// TODO(팀 확인, #85): 유형은 Figma·화면설계서 4.3대로 빨간 테두리 칩. 카드(W-02 원칙)는 굵은 글자라 서로 다름
// TODO(R-01): ROI명은 R-01 rois[].name. 연동 전까지 roi_id를 그대로 표시
function SelectedEventHeader({ event, hasPrev, hasNext, onMove }: SelectedEventHeaderProps) {
  const navigate = useNavigate()
  const state = stateDisplay(event.ended_at)

  return (
    <>
      <StatusChip label={typeLabel(event.type)} tone="red" />
      <h2 className="truncate text-[15px] font-bold text-ivory">
        {event.camera_name ?? event.camera_id} · {event.roi_id}
      </h2>
      <p className="shrink-0 text-xs text-mute">
        {formatKstTime(event.started_at)} 발생 · {state.label}
      </p>

      <div className="ml-auto flex shrink-0 items-center gap-1.5">
        <button
          type="button"
          aria-label="이전 이벤트"
          disabled={!hasPrev}
          onClick={() => onMove(-1)}
          className={moveButtonClass}
        >
          ↑
        </button>
        <button
          type="button"
          aria-label="다음 이벤트"
          disabled={!hasNext}
          onClick={() => onMove(1)}
          className={moveButtonClass}
        >
          ↓
        </button>
        <span className="text-xs text-mute">이벤트 이동</span>
      </div>
      <button
        type="button"
        onClick={() => navigate(`/events/${event.event_id}`)}
        className="h-8 shrink-0 rounded-full border border-line2 px-4 text-xs font-bold text-ivory hover:bg-line"
      >
        상세 보기
      </button>
    </>
  )
}

export default SelectedEventHeader
