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
// 4칸이 폭을 채우고 각 칸은 16:9(높이는 폭에 따라 정해짐). 1280에서 약 206×116, 1920에서 약 360×203
// 세로 공간이 모자라면 이 줄은 그대로 두고 위의 큰 영상이 16:9를 지키며 줄어든다
// TODO(팀 확인, #85): 1080 모니터의 실제 브라우저 화면(높이 약 950)에서는 큰 영상이 약 13% 줄어듦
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
      <div className="grid grid-cols-[repeat(4,minmax(0,1fr))] gap-4">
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
