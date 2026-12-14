import { cameraStatusDisplay, isCameraOffline } from '../../lib/cameraDisplay.ts'
import type { Camera } from '../../types/camera.ts'
import CameraOfflineNotice from './CameraOfflineNotice.tsx'
import VideoFrame from './VideoFrame.tsx'

interface LiveVideoProps {
  /** 지금 크게 보이는 카메라. C-01에 없으면 null */
  camera: Camera | null
}

// 실시간 탭 (화면설계서 W-01 #13·#14, Figma 디자인 v0.3). 영상 위에는 LIVE 표시만 둔다
// camera_id와 마지막 프레임 시각은 탭 줄 오른쪽에 있다 (EventVideoArea)
// 연결 끊김(offline)이면 LIVE 대신 연결 끊김을 보이고 영상 자리 가운데에도 알린다 (타일과 같은 방식)
// bbox·ROI 점선은 #85 범위 밖
function LiveVideo({ camera }: LiveVideoProps) {
  const offline = isCameraOffline(camera?.status)

  return (
    <VideoFrame message={offline ? undefined : '영상 연결 전입니다.'}>
      {/* TODO(#85): WHEP 실시간 영상(webrtc_url) 연결, object-fit: contain. webrtc_url이 null이면 연결하지 않는다 */}
      {offline && <CameraOfflineNotice status={camera?.status ?? null} />}
      <span
        className={`absolute top-2 left-2 flex h-[26px] items-center gap-1.5 rounded-full border border-line2 bg-night/75 px-2.5 text-xs font-bold backdrop-blur-sm ${
          offline ? 'text-red' : 'text-ivory'
        }`}
      >
        <span aria-hidden className="size-2 rounded-full bg-red" />
        {offline ? cameraStatusDisplay(camera?.status).label : 'LIVE'}
      </span>
    </VideoFrame>
  )
}

export default LiveVideo
