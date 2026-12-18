import type { CameraEventCounts } from '../../hooks/useCameraEventCounts.ts'
import { cameraStatusDisplay } from '../../lib/cameraDisplay.ts'
import type { StatusDisplay } from '../../lib/eventDisplay.ts'
import type { Camera } from '../../types/camera.ts'

/**
 * 카메라 상태 배지 (화면설계서 W-01 #3·#17). 2×2 타일과 다른 카메라 썸네일이 같이 쓴다
 * 진행 중이면서 판단 대기인 이벤트가 있으면 "이벤트 n"(빨강), 판단 대기만 있으면 "판단 대기 n"(amber), 없으면 카메라 상태
 */
export function tileBadge(camera: Pick<Camera, 'status'>, counts: CameraEventCounts): StatusDisplay {
  if (counts.openWaiting != null && counts.openWaiting > 0) {
    return { label: `이벤트 ${counts.openWaiting}`, tone: 'red' }
  }
  if (counts.waiting != null && counts.waiting > 0) {
    return { label: `판단 대기 ${counts.waiting}`, tone: 'amber' }
  }
  return cameraStatusDisplay(camera.status)
}
