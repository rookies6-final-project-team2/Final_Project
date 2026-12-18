import type { CameraEventCounts } from '../../hooks/useCameraEventCounts.ts'
import type { Camera } from '../../types/camera.ts'
import StatusChip from '../StatusChip.tsx'
import CameraNameChip from './CameraNameChip.tsx'
import LiveStreamVideo from './LiveStreamVideo.tsx'
import { tileBadge } from './tileBadge.ts'

interface CameraThumbnailProps {
  camera: Camera
  counts: CameraEventCounts
  /** 지금 위에 크게 보이는 카메라 (ivory 테두리) */
  active: boolean
  onClick: (cameraId: string) => void
}

// 다른 카메라 썸네일 (화면설계서 W-01 #17, Figma 디자인 v0.3). 누르면 그 카메라를 위에 크게 보인다
// 이름 칩·상태 배지는 큰 타일과 같이 영상 위에 겹쳐 올린다
// TODO(팀 확인, #85): Figma는 썸네일 아래 줄에 이름·배지를 두지만 타일과 같은 오버레이로 바꿈
// 버튼 이름은 보이는 글자(연결 상태·이름·카메라 ID·배지) + "크게 보기". aria-label로 덮으면 배지가 빠지고
// 보이는 글자와 이름이 달라진다(WCAG 2.5.3, #210). 영상 자리 문구는 이름 칩의 연결 상태와 겹쳐 읽지 않게 숨긴다
function CameraThumbnail({ camera, counts, active, onClick }: CameraThumbnailProps) {
  const badge = tileBadge(camera, counts)
  const hasOpenEvent = (counts.openWaiting ?? 0) > 0
  const border = active ? 'border-ivory shadow-[inset_0_0_0_1px_var(--color-ivory)]' : hasOpenEvent ? 'border-red' : 'border-line2'

  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={() => onClick(camera.camera_id)}
      className={`relative aspect-video overflow-hidden rounded-lg border bg-night text-left hover:border-mute ${border}`}
    >
      {/* 영상 자리. WHEP 실시간 영상, 연결 끊김이면 배지와 별도로 가운데에 알린다
          칸 전체가 버튼이라 실패해도 [다시 연결] 없이 문구만 둔다 (크게 보기에서 다시 연결) */}
      <span aria-hidden className="contents">
        <LiveStreamVideo camera={camera} size="xs" idleText={camera.camera_id} />
      </span>
      <span className="absolute inset-x-1.5 top-1.5 flex items-center gap-1.5">
        <CameraNameChip camera={camera} />
      </span>{' '}
      <span className="absolute right-1.5 bottom-1.5 flex rounded-full bg-night/75 backdrop-blur-sm">
        <StatusChip label={badge.label} tone={badge.tone} />
      </span>{' '}
      <span className="sr-only">크게 보기</span>
    </button>
  )
}

export default CameraThumbnail
