import type { ReactNode } from 'react'
import type { Camera } from '../../types/camera.ts'
import type { EventListItem } from '../../types/event.ts'
import DispatchActions from './DispatchActions.tsx'
import LivePanel from './LivePanel.tsx'
import LiveVideo from './LiveVideo.tsx'
import SelectedEventHeader from './SelectedEventHeader.tsx'

interface SelectedEventViewProps {
  event: EventListItem
  /** 큰 영상에 보일 카메라 (썸네일로 바꿀 수 있음). C-01에 없으면 null */
  viewCamera: Camera | null
  checkedCount: number
  hasPrev: boolean
  hasNext: boolean
  onMove: (delta: 1 | -1) => void
  /** 오른쪽 열 위쪽의 VLM 판정 영역 */
  verdict?: ReactNode
}

// 이벤트 선택 상태의 영상 패널 (화면설계서 W-01 #10~#16, Figma 디자인 v0.3)
// 머리줄에 선택한 이벤트 정보 줄, 본문은 큰 영상(왼쪽)과 VLM 판정·출동 여부(오른쪽 열)
function SelectedEventView({
  event,
  viewCamera,
  checkedCount,
  hasPrev,
  hasNext,
  onMove,
  verdict,
}: SelectedEventViewProps) {
  return (
    <LivePanel
      label="선택한 이벤트"
      header={<SelectedEventHeader event={event} hasPrev={hasPrev} hasNext={hasNext} onMove={onMove} />}
    >
      <div className="flex size-full gap-3">
        <div className="min-w-0 flex-1">
          <LiveVideo
            camera={viewCamera}
            fallbackName={event.camera_name ?? event.camera_id}
            fallbackCameraId={event.camera_id}
          />
        </div>

        <aside className="flex w-[clamp(260px,20vw,340px)] shrink-0 flex-col gap-4 border-l border-line pl-3">
          <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">{verdict}</div>
          <div className="border-t border-line pt-4">
            <DispatchActions checkedCount={checkedCount} />
          </div>
        </aside>
      </div>
    </LivePanel>
  )
}

export default SelectedEventView
