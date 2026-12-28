import { useState } from 'react'
import type { VideoTab } from '../../hooks/useDashboardSelection.ts'
import { useEventDetail } from '../../hooks/useEventDetail.ts'
import type { ReviewKind } from '../../hooks/useReviewDecision.ts'
import type { ReviewTarget } from '../../lib/reviewTargets.ts'
import type { Camera } from '../../types/camera.ts'
import type { EventListItem } from '../../types/event.ts'
import ReviewConfirmDialog from '../review/ReviewConfirmDialog.tsx'
import DispatchActions from './DispatchActions.tsx'
import EventVideoArea from './EventVideoArea.tsx'
import LivePanel from './LivePanel.tsx'
import SelectedEventHeader from './SelectedEventHeader.tsx'
import {
  selectedAsideClass,
  selectedAsideStyle,
  selectedBodyClass,
  selectedBodyStyle,
  selectedVideoColumnStyle,
} from './selectedLayout.ts'
import VlmVerdictPanel from './VlmVerdictPanel.tsx'


interface SelectedEventViewProps {
  event: EventListItem
  /** 큰 영상에 보일 카메라 (썸네일로 바꿀 수 있음). C-01에 없으면 null */
  viewCamera: Camera | null
  /** 체크한 이벤트(표시 순서). [출동]·[출동 안 함]은 이 이벤트 전체에 적용한다 */
  checkedEvents: readonly EventListItem[]
  hasPrev: boolean
  hasNext: boolean
  onMove: (delta: 1 | -1) => void
  /** 큰 영상 탭 (실시간 / 근거 스냅샷 / 구간 재생) */
  tab: VideoTab
  onTabChange: (tab: VideoTab) => void
}

// 이벤트 선택 상태의 영상 패널 (화면설계서 W-01 #10~#16, Figma 디자인 v0.3)
// 머리줄에 선택한 이벤트 정보 줄, 본문은 영상 탭과 큰 영상(왼쪽), 오른쪽 열(VLM 판정 → 출동 여부)
// 큰 영상은 왼쪽 정렬(왼쪽 끝이 정보 줄과 맞음). VLM 판정은 위에서 시작하고, 출동 여부와 겹칠 만큼 길면 VLM 칸만 스크롤
// 배치 값은 selectedLayout.ts (카메라 크게 보기와 같이 씀)
function SelectedEventView({
  event,
  viewCamera,
  checkedEvents,
  hasPrev,
  hasNext,
  onMove,
  tab,
  onTabChange,
}: SelectedEventViewProps) {
  const detailQuery = useEventDetail(event.event_id)
  // 연 순간의 체크 목록을 함께 저장한다. 처리 후 목록이 바뀌어도 팝업은 이 목록으로 보낸다
  const [dialog, setDialog] = useState<{ kind: ReviewKind; targets: ReviewTarget[] } | null>(null)
  const openDialog = (kind: ReviewKind) => setDialog({ kind, targets: [...checkedEvents] })

  return (
    <LivePanel
      label="선택한 이벤트"
      header={
        <SelectedEventHeader
          event={event}
          detail={detailQuery.data}
          hasPrev={hasPrev}
          hasNext={hasNext}
          onMove={onMove}
        />
      }
    >
      <div style={selectedBodyStyle} className={selectedBodyClass}>
        <div style={selectedVideoColumnStyle} className="h-full shrink-0">
          <EventVideoArea
            event={event}
            viewCamera={viewCamera}
            detailQuery={detailQuery}
            tab={tab}
            onTabChange={onTabChange}
          />
        </div>

        <aside style={selectedAsideStyle} className={`${selectedAsideClass} [container:side-column/size]`}>
          {/* VLM 판정: 출동 여부 위의 나머지 높이. 넘치면 이 칸만 스크롤. 아래 16px는 구분선과의 여백 */}
          <div className="scroll-thin min-h-0 flex-1 overflow-y-auto pb-4">
            <VlmVerdictPanel query={detailQuery} />
          </div>
          {/*
            출동 여부: 구분선을 맨 위에 둔 블록이 오른쪽 열 높이의 40%. 내용은 위에서부터 놓고 남는 높이는 아래에 둔다(#263)
            구분선 아래 24px에 제목. 오른쪽 열이 480px 미만(side-short)이면 비율 대신 내용 높이, 제목 위 16px
          */}
          <div className="min-h-[40%] shrink-0 border-t border-line pt-6 side-short:min-h-0 side-short:pt-4">
            <DispatchActions
              checkedCount={checkedEvents.length}
              onReject={() => openDialog('reject')}
              onDispatch={() => openDialog('dispatch')}
            />
          </div>
          {/* 모달 <dialog>는 화면 맨 위 층에 그려져 이 자리의 배치에 영향을 주지 않는다 */}
          {dialog && (
            <ReviewConfirmDialog
              kind={dialog.kind}
              targets={dialog.targets}
              onClose={() => setDialog(null)}
            />
          )}
        </aside>
      </div>
    </LivePanel>
  )
}

export default SelectedEventView
