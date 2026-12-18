import type { UseQueryResult } from '@tanstack/react-query'
import type { CSSProperties } from 'react'
import type { VideoTab } from '../../hooks/useDashboardSelection.ts'
import { formatKstTime } from '../../lib/time.ts'
import type { Camera } from '../../types/camera.ts'
import type { EventListItem } from '../../types/event.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import ClipView from './ClipView.tsx'
import LiveVideo from './LiveVideo.tsx'
import SnapshotView from './SnapshotView.tsx'
import VideoTabs from './VideoTabs.tsx'

/**
 * 탭 줄과 16:9 영상을 같은 폭의 기둥에 넣는다. 폭은 영역 폭과 (영역 높이 − 탭 줄 36 − 간격 12) × 16/9 중 작은 값
 * 그래서 탭 줄 오른쪽 글자가 늘 영상 오른쪽 끝에 맞는다 (cqw·cqh는 감싼 영역 기준)
 */
const columnStyle = { width: 'min(100cqw, calc((100cqh - 48px) * 16 / 9))' } as CSSProperties

interface EventVideoAreaProps {
  event: EventListItem
  /** 실시간 탭에 보일 카메라 (썸네일로 바꿀 수 있음). C-01에 없으면 null */
  viewCamera: Camera | null
  detailQuery: UseQueryResult<EventDetail>
  tab: VideoTab
  onTabChange: (tab: VideoTab) => void
}

/**
 * 탭 줄 오른쪽 표시. 실시간은 화면설계서 W-01 #13대로 camera_id · 마지막 프레임
 * TODO(임시 규칙, #85): 근거 스냅샷은 근거 프레임 시각, 구간 재생은 재생 범위 (문서에 없음)
 */
function tabMeta(tab: VideoTab, event: EventListItem, viewCamera: Camera | null, detail: EventDetail | undefined) {
  if (tab === 'live') {
    return {
      cameraId: viewCamera?.camera_id ?? event.camera_id,
      text: `마지막 프레임 ${formatKstTime(viewCamera?.last_frame_ts)}`,
    }
  }
  if (tab === 'snapshot') {
    return { cameraId: event.camera_id, text: `근거 프레임 ${formatKstTime(detail?.snapshot?.ts)}` }
  }
  const clip = detail?.clip
  return {
    cameraId: event.camera_id,
    text: clip ? `구간 ${formatKstTime(clip.start_at)} ~ ${formatKstTime(clip.end_at)}` : '구간 —',
  }
}

// 선택 상태 큰 영상 영역 (화면설계서 W-01 #13·#14, Figma 디자인 v0.3)
// 위쪽·왼쪽 정렬: 탭 줄 윗변을 오른쪽 열 "VLM 판정" 제목과, 왼쪽 끝을 정보 줄·썸네일 줄과 맞춘다. 남는 세로 공간은 아래로
// 큰 영상 우선: 큰 영상을 먼저 최대 크기로 정하고, 썸네일 줄은 남는 높이(최소 140px)를 가져간다
function EventVideoArea({ event, viewCamera, detailQuery, tab, onTabChange }: EventVideoAreaProps) {
  const meta = tabMeta(tab, event, viewCamera, detailQuery.data)

  return (
    <div className="flex size-full items-start justify-start [container-type:size]">
      <div style={columnStyle} className="flex flex-col gap-3">
        <div className="flex h-9 min-w-0 items-center gap-3">
          <VideoTabs value={tab} onChange={onTabChange} />
          <p className="ml-auto truncate text-xs text-mute tabular-nums">
            <span className="font-bold text-ivory">{meta.cameraId}</span> · {meta.text}
          </p>
        </div>
        <div role="tabpanel" aria-label="영상">
          {tab === 'live' ? (
            <LiveVideo
              camera={viewCamera}
              // 선택한 이벤트 대상만 빨강. 썸네일로 다른 카메라를 보고 있으면 강조하지 않는다
              targetTrackId={viewCamera?.camera_id === event.camera_id ? event.track_id : null}
            />
          ) : tab === 'snapshot' ? (
            <SnapshotView query={detailQuery} />
          ) : (
            <ClipView query={detailQuery} />
          )}
        </div>
      </div>
    </div>
  )
}

export default EventVideoArea
