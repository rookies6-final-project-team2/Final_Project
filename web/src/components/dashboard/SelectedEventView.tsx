import { useState, type CSSProperties } from 'react'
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
import VlmVerdictPanel from './VlmVerdictPanel.tsx'

/**
 * 큰 영상 기둥(탭 줄 포함) 폭 --video-w. 오른쪽 열 기준 폭 clamp(260px, 20vw, 340px)과 간격 12px를 먼저 비워 둔 폭,
 * (본문 높이 − 탭 줄 48px) × 16/9 중 작은 값. cqw·cqh는 이 변수를 쓰는 자식 기준이라 본문 상자 크기다
 * 썸네일 줄(CameraThumbnailRow)은 같은 식으로 큰 영상 크기를 미리 계산해 남는 높이만 가져간다
 * 오른쪽 열은 그 옆에 남는 폭을 모두 가져가되 260~480px. 480px를 넘는 남는 폭은 패널 오른쪽 끝에 빈 공간으로 둔다
 * 오른쪽 열 높이는 탭 줄 + 큰 영상 높이라, 출동 여부의 아래 끝이 큰 영상 아래 끝에 맞는다
 * TODO(팀 확인, #85): 큰 영상 왼쪽 정렬, 오른쪽 열 가변 폭(260~480px), 출동 여부를 큰 영상 아래 끝에 맞춤
 */
const bodyStyle = {
  '--video-w': 'min(calc(100cqw - clamp(260px, 20vw, 340px) - 12px), calc((100cqh - 48px) * 16 / 9))',
} as CSSProperties
const videoColumnStyle = { width: 'var(--video-w)' } as CSSProperties
const asideStyle = { height: 'calc(48px + var(--video-w) * 9 / 16)' } as CSSProperties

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
      <div style={bodyStyle} className="flex size-full items-start gap-3 [container-type:size]">
        <div style={videoColumnStyle} className="h-full shrink-0">
          <EventVideoArea
            event={event}
            viewCamera={viewCamera}
            detailQuery={detailQuery}
            tab={tab}
            onTabChange={onTabChange}
          />
        </div>

        <aside
          style={asideStyle}
          className="flex min-w-[260px] max-w-[480px] flex-1 flex-col border-l border-line pl-3 [container:side-column/size]"
        >
          {/* VLM 판정: 위쪽 나머지(약 60%). 넘치면 이 칸만 스크롤. 아래 16px는 구분선과의 여백 */}
          <div className="scroll-thin min-h-0 flex-1 overflow-y-auto pb-4">
            <VlmVerdictPanel query={detailQuery} />
          </div>
          {/*
            출동 여부: 구분선을 맨 위에 둔 블록이 오른쪽 열 높이의 40% (아래 끝 = 큰 영상 아래 끝)
            구분선 아래 24px에 제목. 오른쪽 열이 480px 미만(side-short)이면 비율 대신 내용 높이
            (153px = 구분선 1 + 위 여백 16 + 제목 20 + 12 + ✓ 안내 16 + 12 + 버튼 48 + 12 + 자동 배치 안내 16)
          */}
          <div className="flex h-[40%] min-h-[153px] shrink-0 flex-col border-t border-line pt-6 side-short:h-auto side-short:pt-4">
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
