import { useEffect, useRef, type CSSProperties } from 'react'
import { useCameraEventCounts } from '../../hooks/useCameraEventCounts.ts'
import { NO_HIGHLIGHT, useHighlightTracks } from '../../hooks/useHighlightTracks.ts'
import { formatKstTime } from '../../lib/time.ts'
import type { Camera } from '../../types/camera.ts'
import StatusChip from '../StatusChip.tsx'
import LivePanel from './LivePanel.tsx'
import LiveRoiToggle from './LiveRoiToggle.tsx'
import LiveVideo from './LiveVideo.tsx'
import { tileBadge } from './tileBadge.ts'

/**
 * 큰 영상 폭: 본문 폭과 (본문 높이 × 16/9) 중 작은 값. cqw·cqh는 본문 상자 기준
 * 이벤트 선택 상태와 달리 탭 줄(48px)·오른쪽 열이 없어 그만큼 더 크다. 썸네일 줄 높이 계산은 이벤트 선택 상태와 같은 식을 쓴다
 */
const videoStyle = { width: 'min(100cqw, 100cqh * 16 / 9)' } as CSSProperties

interface CameraFocusViewProps {
  camera: Camera
  onClose: () => void
}

// 카메라 크게 보기 (선택 없음 상태에서 카메라 타일을 누름)
// - 머리줄: 카메라명 · camera_id(IR), 상태 배지 / 오른쪽 마지막 프레임, ROI 표시 토글, [닫기]. 열리면 [닫기]에 키보드 초점을 둔다
// - 본문: 큰 실시간 영상(LiveVideo)만. 탭 줄·제목 줄은 두지 않는다(머리줄·LIVE 표시와 겹침)
//   ROI 표시 토글을 따르고, 이 카메라의 진행 중 이벤트 대상은 빨강(2×2 타일과 같음)
// - VLM 판정·출동 칸은 두지 않고, 큰 영상(16:9)을 본문 높이에 맞춰 키운 뒤 패널 가로 가운데에 둔다
// TODO(임시 규칙, #185): 카메라 크게 보기는 화면설계서 W-01에 없다(이벤트 선택 상태 #17 썸네일 확대만 있음)
function CameraFocusView({ camera, onClose }: CameraFocusViewProps) {
  const counts = useCameraEventCounts([camera.camera_id])[camera.camera_id] ?? {}
  const badge = tileBadge(camera, counts)
  const highlight = useHighlightTracks().get(camera.camera_id) ?? NO_HIGHLIGHT
  const closeRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    closeRef.current?.focus()
  }, [])

  return (
    <LivePanel
      label="카메라 크게 보기"
      header={
        <>
          <h2 className="truncate text-[15px] font-bold text-ivory">{camera.name}</h2>
          <span className="shrink-0 text-xs text-mute">
            {camera.camera_id}
            {camera.is_ir && ' · IR'}
          </span>
          <StatusChip label={badge.label} tone={badge.tone} />
          <span className="ml-auto shrink-0 text-xs text-mute tabular-nums">
            마지막 프레임 <span className="text-ivory">{formatKstTime(camera.last_frame_ts)}</span>
          </span>
          <LiveRoiToggle />
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            className="h-8 shrink-0 rounded-full border border-line2 px-4 text-xs font-bold text-ivory hover:bg-line"
          >
            닫기
          </button>
        </>
      }
    >
      <div className="flex size-full items-start justify-center [container-type:size]">
        <div style={videoStyle} className="shrink-0">
          <LiveVideo camera={camera} targetTrackId={null} highlightTracks={highlight} />
        </div>
      </div>
    </LivePanel>
  )
}

export default CameraFocusView
