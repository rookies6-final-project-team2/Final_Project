import { Link } from 'react-router'
import type { CameraEventCounts } from '../../hooks/useCameraEventCounts.ts'
import { cameraStatusDisplay } from '../../lib/cameraDisplay.ts'
import type { StatusDisplay } from '../../lib/eventDisplay.ts'
import { formatKstTime } from '../../lib/time.ts'
import type { Camera } from '../../types/camera.ts'
import StatusChip from '../StatusChip.tsx'
import CameraNameChip from './CameraNameChip.tsx'

interface CameraTileProps {
  camera: Camera
  counts: CameraEventCounts
}

/** 영상 위 오버레이 바탕: 반투명 night (기존 토큰에 투명도만 준다) */
const overlayClass = 'rounded-full border border-line2 bg-night/75 backdrop-blur-sm'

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

// 카메라 타일 (화면설계서 W-01 #2·#3). 타일 전체가 16:9 영상 자리이고,
// 이름 칩·상태 배지(위)와 마지막 프레임·[ROI 설정](아래)을 영상 네 모서리에 겹쳐 올린다
// TODO(팀 확인, #85): Figma는 타일 머리줄·아랫줄에 두지만, 영상을 크게 보이려고 영상 위 오버레이로 바꿈
function CameraTile({ camera, counts }: CameraTileProps) {
  const badge = tileBadge(camera, counts)
  // 진행 중 이벤트가 있을 때만 타일 빨간 테두리 (연결 끊김의 빨간 배지와 구분)
  const hasOpenEvent = (counts.openWaiting ?? 0) > 0

  return (
    <article
      aria-label={`${camera.name} (${camera.camera_id})`}
      className={`relative aspect-video overflow-hidden rounded-lg border bg-night ${
        hasOpenEvent ? 'border-red' : 'border-line2'
      }`}
    >
      {/* 영상 자리. 영상을 넣을 때 object-fit: contain으로 비율을 지킨다
          TODO(#85): WHEP 실시간 영상(webrtc_url) 연결 */}
      <div className="flex size-full items-center justify-center text-sm text-faint">
        영상 연결 전입니다.
      </div>

      <div className="absolute inset-x-2 top-2 flex items-center gap-2">
        <CameraNameChip camera={camera} />
        {/* 상태 칩은 자체 테두리가 있어 바탕만 깐다 */}
        <span className="ml-auto shrink-0 rounded-full bg-night/75 backdrop-blur-sm">
          <StatusChip label={badge.label} tone={badge.tone} />
        </span>
      </div>

      <div className="absolute inset-x-2 bottom-2 flex items-center gap-2">
        <span className={`flex h-[26px] items-center px-2.5 text-xs text-mute ${overlayClass}`}>
          마지막 프레임&nbsp;<span className="text-ivory">{formatKstTime(camera.last_frame_ts)}</span>
        </span>
        <Link
          to={`/roi/${camera.camera_id}`}
          className={`ml-auto flex h-[26px] items-center px-2.5 text-xs text-ivory hover:bg-line ${overlayClass}`}
        >
          ROI 설정
        </Link>
      </div>
    </article>
  )
}

export default CameraTile
