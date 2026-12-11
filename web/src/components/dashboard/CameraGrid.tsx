import type { CSSProperties, ReactNode } from 'react'
import { useCameraEventCounts } from '../../hooks/useCameraEventCounts.ts'
import { useCameras } from '../../hooks/useCameras.ts'
import { toCameraSlots } from '../../lib/cameraSlots.ts'
import CameraTile from './CameraTile.tsx'
import EmptyCameraTile from './EmptyCameraTile.tsx'

/**
 * 2×2 칸 하나의 폭. 타일(16:9)이 영역의 폭과 높이를 모두 넘지 않도록 둘 중 작은 값을 쓴다
 * - 폭 기준: (영역 폭 - 칸 간격 16px) / 2
 * - 높이 기준: (영역 높이 - 칸 간격 16px) / 2 × 16/9
 * cqw·cqh는 격자를 감싼 상자(container-type: size) 기준. 남는 공간은 격자 바깥(위아래 또는 양옆)에 둔다
 */
const gridStyle = {
  '--tile-w': 'min(calc((100cqw - 16px) / 2), calc((100cqh - 16px) / 2 * 16 / 9))',
} as CSSProperties

interface CameraGridProps {
  /**
   * 패널 머리줄(높이 44px, 아래 구분선) 안에 넣을 내용. 없으면 머리줄을 그리지 않는다
   * 선택 없음 상태는 머리줄 없이 영상만, 이벤트 선택 상태는 선택한 이벤트 정보 줄을 넣는다
   */
  header?: ReactNode
}

// 실시간 영상 패널 (화면설계서 W-01 #1·#2, Figma 디자인 v0.3). 오른쪽 처리할 이벤트 패널과 같은 상자
// TODO(팀 확인, #85): 화면설계서 W-01 #1의 "2×2 / 1×2 전환" 대신 2×2 고정, 항상 4칸(남는 칸은 빈 타일)
// TODO(팀 확인, #85): 화면설계서 W-01 #1의 영상 헤더("실시간 영상 · 전체 카메라")를 선택 없음 상태에서는 없앰
// TODO(팀 확인, #85): 안쪽 여백 12px, 칸 간격 16px은 Figma와 다름
// ROI 표시 토글은 ROI 점선이 #85 범위 밖이라 넣지 않는다
function CameraGrid({ header }: CameraGridProps) {
  const cameras = useCameras()
  const items = cameras.data?.items ?? []
  const slots = toCameraSlots(items)
  const counts = useCameraEventCounts(
    slots.flatMap((camera) => (camera ? [camera.camera_id] : [])),
  )

  return (
    <section
      aria-label="실시간 영상"
      className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-lg border border-line2 bg-panel"
    >
      {header != null && (
        <div className="flex h-11 shrink-0 items-center border-b border-line px-3">{header}</div>
      )}

      <div className="min-h-0 flex-1 p-3">
        {cameras.isPending ? (
          <p className="text-sm text-mute">불러오는 중입니다.</p>
        ) : cameras.isError ? (
          <div className="flex items-center gap-3 text-sm">
            <span className="text-red">카메라 목록을 불러오지 못했습니다.</span>
            <button
              type="button"
              onClick={() => cameras.refetch()}
              className="rounded border border-line2 px-2.5 py-1 text-xs text-ivory hover:bg-line"
            >
              다시 시도
            </button>
          </div>
        ) : items.length === 0 ? (
          // 카메라 0대는 화면설계서 6장 문구를 그대로 쓴다
          <p className="flex h-full items-center justify-center text-sm text-mute">
            등록된 카메라가 없습니다.
          </p>
        ) : (
          <div className="size-full [container-type:size]">
            <div
              style={gridStyle}
              className="grid h-full grid-cols-[repeat(2,var(--tile-w))] content-center justify-center gap-4"
            >
              {slots.map((camera, i) =>
                camera ? (
                  <CameraTile
                    key={camera.camera_id}
                    camera={camera}
                    counts={counts[camera.camera_id] ?? {}}
                  />
                ) : (
                  <EmptyCameraTile key={`empty-${i}`} />
                ),
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  )
}

export default CameraGrid
