import { cameraStatusDisplay } from '../../lib/cameraDisplay.ts'
import type { Camera } from '../../types/camera.ts'

interface CameraOfflineNoticeProps {
  status: Camera['status']
  /** sm 큰 타일·선택 영상, xs 썸네일 */
  size?: 'sm' | 'xs'
}

// 영상 자리 가운데 "연결 끊김" 표시 (화면설계서 4.3 camera.status offline)
// 오른쪽 위 배지가 "이벤트 n"·"판단 대기 n"이면 카메라 상태가 가려지므로 영상 자리에 함께 보인다
// 문구는 카메라 상태 매핑(lib/cameraDisplay.ts)에서 가져온다
function CameraOfflineNotice({ status, size = 'sm' }: CameraOfflineNoticeProps) {
  const { label } = cameraStatusDisplay(status)
  return (
    <span
      role="status"
      className={`absolute inset-0 flex items-center justify-center gap-1.5 font-bold text-type-alert ${
        size === 'sm' ? 'text-sm' : 'text-xs'
      }`}
    >
      <span aria-hidden className="size-2 shrink-0 rounded-full bg-red" />
      {label}
    </span>
  )
}

export default CameraOfflineNotice
