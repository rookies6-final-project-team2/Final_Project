import { stateDisplay } from '../../lib/eventDisplay.ts'
import { formatKstDateTime } from '../../lib/time.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import EventTypeChip from '../EventTypeChip.tsx'
import StatusChip from '../StatusChip.tsx'

interface EventDetailHeaderProps {
  detail: EventDetail
  /** R-01 rois[].name. 찾지 못하면 roi_id */
  roiName: string
}

// W-03 제목 (화면설계서 W-03 #2, Figma 디자인 v0.3 "W-03_이벤트상세")
// 유형 칩, "카메라명 · ROI명"(20 Bold), 상태 칩(진행 중·종료, 출동이 처리 완료면 "처리 완료" 추가), 발생 일시
function EventDetailHeader({ detail, roiName }: EventDetailHeaderProps) {
  const state = stateDisplay(detail.ended_at)
  const completed = detail.dispatch?.status === 'COMPLETED'

  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <EventTypeChip type={detail.type} />
      <h1 className="text-xl font-bold text-ivory break-keep">
        {detail.camera_name ?? detail.camera_id} · {roiName}
      </h1>
      <StatusChip label={state.label} tone={state.tone} />
      {completed && <StatusChip label="처리 완료" tone="green" />}
      <p className="text-[13px] text-mute tabular-nums">{formatKstDateTime(detail.started_at)} 발생</p>
    </div>
  )
}

export default EventDetailHeader
