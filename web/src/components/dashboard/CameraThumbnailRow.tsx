import type { CSSProperties } from 'react'
import { useCameraEventCounts } from '../../hooks/useCameraEventCounts.ts'
import type { Camera } from '../../types/camera.ts'
import { toCameraSlots } from '../../lib/cameraSlots.ts'
import CameraThumbnail from './CameraThumbnail.tsx'
import EmptyCameraTile from './EmptyCameraTile.tsx'

interface CameraThumbnailRowProps {
  cameras: Camera[]
  /** 위에 크게 보이는 카메라 */
  activeCameraId: string | null
  onSelectCamera: (cameraId: string) => void
}

// 다른 카메라 줄 (화면설계서 W-01 #17, Figma 디자인 v0.3). 선택 없음 상태의 2×2와 같은 4칸 규칙(toCameraSlots)
// 크게 보이는 카메라도 포함하고 ivory 테두리로 표시한다
// 각 칸은 16:9. 4칸은 왼쪽부터 놓고 남는 폭은 오른쪽에 둔다
// TODO(팀 확인, #85): 높이 규칙. 큰 영상을 먼저 최대 크기로 정하고 썸네일은 남는 높이를 가져간다
//   - 높이는 최소 140px(4칸이 폭을 채울 때 높이가 그보다 낮으면 그 높이), 최대 4칸이 폭을 채울 때의 높이
//   - 세로가 모자라면 140px로 두고 큰 영상이 줄어든다
//   - 1280×720 206×116, 1920×1080 약 358×202, 1920×950 249×140
/**
 * 썸네일 높이 --thumb-h. cqw·cqh는 왼쪽 영역(DashboardPage의 크기 기준 상자)
 * 고정 높이 162px = 영상 패널 테두리 2 + 머리줄 44 + 안쪽 여백 24 + 패널·썸네일 줄 간격 16 + 썸네일 제목 줄 28 + 탭 줄 48
 * 큰 영상 폭 한계 높이 = (영역 폭 − 패널 테두리·여백 26 − 오른쪽 열 기준 폭 − 간격 12) × 9/16 (SelectedEventView와 같은 식)
 */
const gridStyle = {
  '--thumb-full': 'calc((100cqw - 48px) / 4 * 9 / 16)',
  '--thumb-min': 'min(140px, var(--thumb-full))',
  '--video-h-max': 'calc((100cqw - 26px - clamp(260px, 20vw, 340px) - 12px) * 9 / 16)',
  '--thumb-h': 'clamp(var(--thumb-min), calc(100cqh - 162px - var(--video-h-max)), var(--thumb-full))',
  gridTemplateColumns: 'repeat(4, calc(var(--thumb-h) * 16 / 9))',
} as CSSProperties

function CameraThumbnailRow({ cameras, activeCameraId, onSelectCamera }: CameraThumbnailRowProps) {
  const slots = toCameraSlots(cameras)
  // 2×2 타일과 같은 쿼리 키라 캐시를 같이 쓴다
  const counts = useCameraEventCounts(slots.flatMap((camera) => (camera ? [camera.camera_id] : [])))

  return (
    <section aria-labelledby="other-cameras-title" className="flex shrink-0 flex-col gap-2">
      <div className="flex items-baseline">
        <h2 id="other-cameras-title" className="text-sm font-bold text-mute">
          다른 카메라
        </h2>
        <span className="ml-auto text-xs text-faint">선택 시 상단에 확대 표시</span>
      </div>
      <div style={gridStyle} className="grid gap-4">
        {slots.map((camera, i) =>
          camera ? (
            <CameraThumbnail
              key={camera.camera_id}
              camera={camera}
              counts={counts[camera.camera_id] ?? {}}
              active={camera.camera_id === activeCameraId}
              onClick={onSelectCamera}
            />
          ) : (
            <EmptyCameraTile key={`empty-${i}`} />
          ),
        )}
      </div>
    </section>
  )
}

export default CameraThumbnailRow
