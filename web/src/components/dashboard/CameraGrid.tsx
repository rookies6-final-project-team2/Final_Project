import { useCameraEventCounts } from '../../hooks/useCameraEventCounts.ts'
import { useCameras } from '../../hooks/useCameras.ts'
import CameraTile from './CameraTile.tsx'

export type CameraLayout = '2x2' | '1x2'

const LAYOUTS: { id: CameraLayout; label: string }[] = [
  { id: '2x2', label: '2×2' },
  { id: '1x2', label: '1×2' },
]

interface CameraGridProps {
  layout: CameraLayout
  onLayoutChange: (layout: CameraLayout) => void
}

// 실시간 영상 영역 (화면설계서 W-01 #1·#2): 헤더, 레이아웃 전환, 카메라 타일
// TODO(#85): 2×2 / 1×2 모양은 문서에 없어 임시로 정함. 2×2는 2열 격자(빈 칸 없음), 1×2는 1열 세로 2칸
function CameraGrid({ layout, onLayoutChange }: CameraGridProps) {
  const cameras = useCameras()
  const items = cameras.data?.items ?? []
  const counts = useCameraEventCounts(items.map((c) => c.camera_id))
  const fill = layout === '1x2'

  return (
    <section aria-labelledby="live-title" className="flex min-h-0 min-w-0 flex-1 flex-col gap-3">
      <div className="flex h-9 shrink-0 items-center gap-3">
        <h2 id="live-title" className="text-sm font-bold text-ivory">
          실시간 영상 · 전체 카메라
        </h2>
        <div role="group" aria-label="레이아웃" className="ml-auto flex rounded-full border border-line2 p-0.5">
          {LAYOUTS.map(({ id, label }) => (
            <button
              key={id}
              type="button"
              aria-pressed={layout === id}
              onClick={() => onLayoutChange(id)}
              className={`h-7 rounded-full px-3 text-xs font-bold ${
                layout === id ? 'bg-raised text-ivory' : 'text-mute hover:text-ivory'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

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
        <p className="flex flex-1 items-center justify-center rounded-lg border border-line2 bg-panel text-sm text-mute">
          등록된 카메라가 없습니다.
        </p>
      ) : (
        <div
          className={`grid min-h-0 gap-3 ${
            fill ? 'flex-1 auto-rows-fr grid-cols-1' : 'scroll-thin grid-cols-2 content-start overflow-y-auto'
          }`}
        >
          {items.map((camera) => (
            <CameraTile
              key={camera.camera_id}
              camera={camera}
              counts={counts[camera.camera_id] ?? {}}
              fill={fill}
            />
          ))}
        </div>
      )}
    </section>
  )
}

export default CameraGrid
