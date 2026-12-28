import { useNavigate } from 'react-router'
import { useNow } from '../../hooks/useNow.ts'
import { useRoiConfig } from '../../hooks/useRoiConfig.ts'
import { stateDisplay, typeLabel } from '../../lib/eventDisplay.ts'
import { formatDwell, formatKst } from '../../lib/time.ts'
import type { EventListItem } from '../../types/event.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import StatusChip from '../StatusChip.tsx'
import LiveRoiToggle from './LiveRoiToggle.tsx'

interface SelectedEventHeaderProps {
  event: EventListItem
  /** E-02 상세. 체류 시간(entered_at)에 쓴다. 받기 전에는 undefined */
  detail?: EventDetail
  hasPrev: boolean
  hasNext: boolean
  onMove: (delta: 1 | -1) => void
}

const moveButtonClass =
  'flex size-7 items-center justify-center rounded border border-line2 text-sm text-ivory hover:bg-line disabled:cursor-not-allowed disabled:opacity-40'

// 선택한 이벤트 정보 줄 (화면설계서 W-01 #10·#11·#12, Figma 디자인 v0.3). 영상 패널 머리줄 자리에 들어간다
// 유형 칩, "카메라명 · ROI명", 발생 시각 · 진행 상태 · 체류 시간 / ROI 표시 토글 / ↑↓ 이벤트 이동 / [상세 보기]
// TODO(팀 확인, #85): 유형은 Figma·화면설계서 4.3대로 빨간 테두리 칩. 카드(W-02 원칙)는 굵은 글자라 서로 다름
// ROI명은 R-01 rois[].name. 받기 전이거나 없으면 roi_id를 그대로 표시. 지난 날짜 이벤트도 있어 발생 시각은 카드처럼 날짜까지 보인다
function SelectedEventHeader({ event, detail, hasPrev, hasNext, onMove }: SelectedEventHeaderProps) {
  const navigate = useNavigate()
  const state = stateDisplay(event.ended_at)
  const rois = useRoiConfig(event.camera_id)
  const roiName = rois.data?.rois.find((roi) => roi.roi_id === event.roi_id)?.name.trim() || event.roi_id

  // 체류 시간: entered_at ~ ended_at, 진행 중이면 지금까지 (1초마다 갱신). E-02를 받기 전에는 빼고 표시
  const ongoing = detail != null && detail.ended_at == null
  const now = useNow(ongoing)
  const dwellMs = detail == null ? null : (detail.ended_at ?? now) - detail.entered_at

  return (
    <>
      <StatusChip label={typeLabel(event.type)} tone="red" />
      <h2 className="truncate text-[15px] font-bold text-ivory">
        {event.camera_name ?? event.camera_id} · {roiName}
      </h2>
      <p className="shrink-0 text-xs text-mute tabular-nums">
        {formatKst(event.started_at)} 발생 · {state.label}
        {dwellMs != null && ` · 체류 ${formatDwell(dwellMs)}`}
      </p>

      <LiveRoiToggle className="ml-auto" />
      <div className="flex shrink-0 items-center gap-1.5">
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
