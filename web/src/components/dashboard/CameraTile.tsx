import { Link } from 'react-router'
import type { CameraEventCounts } from '../../hooks/useCameraEventCounts.ts'
import { cameraStatusDisplay } from '../../lib/cameraDisplay.ts'
import type { StatusDisplay } from '../../lib/eventDisplay.ts'
import { formatKstTime } from '../../lib/time.ts'
import type { Camera } from '../../types/camera.ts'
import StatusChip from '../StatusChip.tsx'

interface CameraTileProps {
  camera: Camera
  counts: CameraEventCounts
  /** true면 영상 영역이 남는 높이를 모두 채움(1×2), false면 16:9(2×2) */
  fill: boolean
}

/**
 * 타일 상태 배지 (화면설계서 W-01 #3)
 * 진행 중 이벤트가 있으면 "이벤트 n"(빨강), 판단 대기만 있으면 "판단 대기 n"(amber), 없으면 카메라 상태
 */
function tileBadge(camera: Camera, counts: CameraEventCounts): StatusDisplay {
  if (counts.openWaiting != null && counts.openWaiting > 0) {
    return { label: `이벤트 ${counts.openWaiting}`, tone: 'red' }
  }
  if (counts.waiting != null && counts.waiting > 0) {
    return { label: `판단 대기 ${counts.waiting}`, tone: 'amber' }
  }
  return cameraStatusDisplay(camera.status)
}

// 카메라 타일 (화면설계서 W-01 #2·#3): 카메라명, camera_id, IR, 영상, 마지막 프레임, [ROI 설정]
function CameraTile({ camera, counts, fill }: CameraTileProps) {
  const badge = tileBadge(camera, counts)
  // 진행 중 이벤트가 있을 때만 타일 빨간 테두리 (연결 끊김의 빨간 배지와 구분)
  const hasOpenEvent = (counts.openWaiting ?? 0) > 0

  return (
    <article
      aria-label={`${camera.name} (${camera.camera_id})`}
      className={`flex min-h-0 flex-col overflow-hidden rounded-lg border bg-panel ${
        hasOpenEvent ? 'border-red' : 'border-line2'
      }`}
    >
      <header className="flex h-11 shrink-0 items-center gap-2 px-3.5">
        <span className="truncate text-sm font-bold text-ivory">{camera.name}</span>
        <span className="shrink-0 text-xs text-mute">{camera.camera_id}</span>
        {camera.is_ir && <StatusChip label="IR" tone="gray" />}
        <span className="ml-auto shrink-0">
          <StatusChip label={badge.label} tone={badge.tone} />
        </span>
      </header>

      {/* 영상 자리. TODO(#85): WHEP 실시간 영상(webrtc_url) 연결 */}
      <div
        className={`flex items-center justify-center bg-night text-sm text-faint ${
          fill ? 'min-h-0 flex-1' : 'aspect-video'
        }`}
      >
        영상 연결 전입니다.
      </div>

      <footer className="flex h-11 shrink-0 items-center gap-3 px-3.5">
        <span className="text-xs text-mute">
          마지막 프레임 <span className="text-ivory">{formatKstTime(camera.last_frame_ts)}</span>
        </span>
        <Link
          to={`/roi/${camera.camera_id}`}
          className="ml-auto rounded border border-line2 px-2.5 py-1 text-xs text-ivory hover:bg-raised"
        >
          ROI 설정
        </Link>
      </footer>
    </article>
  )
}

export default CameraTile
