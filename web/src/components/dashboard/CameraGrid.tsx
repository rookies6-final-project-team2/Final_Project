import type { CSSProperties } from 'react'
import { useCameraEventCounts } from '../../hooks/useCameraEventCounts.ts'
import { useCameras } from '../../hooks/useCameras.ts'
import { NO_HIGHLIGHT, useHighlightTracks } from '../../hooks/useHighlightTracks.ts'
import { useLiveRoiVisible } from '../../hooks/useLiveRoiVisible.ts'
import { toCameraSlots } from '../../lib/cameraSlots.ts'
import { Toggle } from '../roi/RoiFormControls.tsx'
import CameraTile from './CameraTile.tsx'
import EmptyCameraTile from './EmptyCameraTile.tsx'
import LivePanel from './LivePanel.tsx'

/**
 * 2×2 칸 하나의 폭. 타일(16:9)이 영역의 폭과 높이를 모두 넘지 않도록 둘 중 작은 값을 쓴다
 * - 폭 기준: (영역 폭 - 칸 간격 16px) / 2
 * - 높이 기준: (영역 높이 - 칸 간격 16px) / 2 × 16/9
 * cqw·cqh는 격자를 감싼 상자(container-type: size) 기준. 격자는 머리줄 아래 영역의 세로·가로 가운데(남는 공간은 위아래·양옆에 같게)
 */
const gridStyle = {
  '--tile-w': 'min(calc((100cqw - 16px) / 2), calc((100cqh - 16px) / 2 * 16 / 9))',
} as CSSProperties

// 선택 없음 상태의 실시간 영상 패널 (화면설계서 W-01 #1·#2, Figma 디자인 v0.3)
// 머리줄은 선택 상태 정보 줄과 같은 LivePanel 머리줄(44px)이라, 선택·해제할 때 영상 영역 시작 위치가 같다
// TODO(팀 확인, #85): 화면설계서 W-01 #1의 "2×2 / 1×2 전환" 대신 2×2 고정, 항상 4칸(남는 칸은 빈 타일)
// TODO(팀 확인, #85): 선택 없음 머리줄 복원("실시간 영상 · 전체 카메라"). 레이아웃 전환은 넣지 않음(화면설계서 W-01 #1과 다름)
// 머리줄 오른쪽 끝에 ROI 표시 토글(화면설계서 W-01 #1). 타일과 이벤트 선택 상태의 큰 영상이 같은 값을 쓴다
// TODO(팀 확인, #85): 머리줄 높이 44px(Figma 66px), 안쪽 여백 12px, 칸 간격 16px은 Figma와 다름
function CameraGrid() {
  const cameras = useCameras()
  const items = cameras.data?.items ?? []
  const slots = toCameraSlots(items)
  const counts = useCameraEventCounts(
    slots.flatMap((camera) => (camera ? [camera.camera_id] : [])),
  )
  // 실시간 박스 강조: 카메라별 진행 중 이벤트 대상 (화면설계서 W-01 #4)
  const highlightTracks = useHighlightTracks()
  const [showRois, setShowRois] = useLiveRoiVisible()

  return (
    <LivePanel
      label="실시간 영상"
      header={
        <>
          {/* Figma 선택 없음: 제목 16px Bold ivory, 보조 13.5px Regular mute */}
          <h2 className="text-base font-bold text-ivory">실시간 영상</h2>
          <span className="text-[13.5px] text-mute">전체 카메라</span>
          <span className="ml-auto flex items-center gap-2 text-[13px] text-mute">
            <span aria-hidden>ROI 표시</span>
            <Toggle checked={showRois} onChange={setShowRois} label="ROI 표시" />
          </span>
        </>
      }
    >
      {cameras.isPending ? (
        <p className="text-sm text-mute">불러오는 중입니다.</p>
      ) : cameras.isError && cameras.data == null ? (
        // 다시 불러오기만 실패했으면 이전 타일을 그대로 보인다 (처음 조회 실패일 때만 안내)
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
                  highlightTracks={highlightTracks.get(camera.camera_id) ?? NO_HIGHLIGHT}
                />
              ) : (
                <EmptyCameraTile key={`empty-${i}`} />
              ),
            )}
          </div>
        </div>
      )}
    </LivePanel>
  )
}

export default CameraGrid
