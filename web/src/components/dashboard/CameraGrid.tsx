import { useEffect, type CSSProperties } from 'react'
import { useCameraEventCounts } from '../../hooks/useCameraEventCounts.ts'
import { useCameras } from '../../hooks/useCameras.ts'
import { NO_HIGHLIGHT, useHighlightTracks } from '../../hooks/useHighlightTracks.ts'
import { toCameraSlots } from '../../lib/cameraSlots.ts'
import { cameraOpenButtonId } from './cameraFocus.ts'
import CameraTile from './CameraTile.tsx'
import EmptyCameraTile from './EmptyCameraTile.tsx'
import LivePanel from './LivePanel.tsx'
import LiveRoiToggle from './LiveRoiToggle.tsx'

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
// 머리줄 오른쪽 끝에 ROI 표시 토글(화면설계서 W-01 #1). 이벤트 선택·카메라 크게 보기 머리줄의 토글과 같은 값이다
// TODO(팀 확인, #85): 머리줄 높이 44px(Figma 66px), 안쪽 여백 12px, 칸 간격 16px은 Figma와 다름
interface CameraGridProps {
  /** 카메라 타일을 누름: 그 카메라를 크게 보기 */
  onOpenCamera: (cameraId: string) => void
  /** 크게 보기에서 돌아왔을 때 키보드 초점을 되돌릴 카메라 */
  returnFocusCameraId: string | null
}

function CameraGrid({ onOpenCamera, returnFocusCameraId }: CameraGridProps) {
  const cameras = useCameras()
  const items = cameras.data?.items ?? []
  const slots = toCameraSlots(items)
  const counts = useCameraEventCounts(
    slots.flatMap((camera) => (camera ? [camera.camera_id] : [])),
  )
  // 실시간 박스 강조: 카메라별 진행 중 이벤트 대상 (화면설계서 W-01 #4)
  const highlightTracks = useHighlightTracks()

  // 크게 보기를 닫고 돌아오면 그 카메라 타일 버튼에 초점을 둔다(키보드로 이어서 쓸 수 있게). 처음 그릴 때 한 번만
  useEffect(() => {
    if (returnFocusCameraId == null) return
    document.getElementById(cameraOpenButtonId(returnFocusCameraId))?.focus({ preventScroll: true })
    // eslint-disable-next-line react-hooks/exhaustive-deps -- 돌아온 순간에만 옮긴다
  }, [])

  return (
    <LivePanel
      label="실시간 영상"
      header={
        <>
          {/* 패널 제목은 14px Bold (화면설계서 4.2). Figma는 16px */}
          <h2 className="text-sm font-bold text-ivory">실시간 영상</h2>
          <span className="text-[13px] text-mute">전체 카메라</span>
          <LiveRoiToggle className="ml-auto" />
        </>
      }
    >
      {cameras.isPending ? (
        <p className="text-sm text-mute">불러오는 중입니다.</p>
      ) : cameras.isError && cameras.data == null ? (
        // 다시 불러오기만 실패했으면 이전 타일을 그대로 보인다 (처음 조회 실패일 때만 안내)
        <div className="flex items-center gap-3 text-sm">
          <span className="text-type-alert">카메라 목록을 불러오지 못했습니다.</span>
          <button
            type="button"
            onClick={() => cameras.refetch()}
            className="h-8 rounded-full border border-line2 px-4 text-xs font-bold text-ivory hover:bg-line"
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
                  onOpen={onOpenCamera}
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
