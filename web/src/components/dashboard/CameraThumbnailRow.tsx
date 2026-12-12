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
// 썸네일은 높이 120px(폭 약 213px)까지만 키워 1920 화면에서도 위의 큰 영상을 줄이지 않는다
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
      <div className="grid grid-cols-[repeat(4,minmax(0,213px))] gap-4">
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
