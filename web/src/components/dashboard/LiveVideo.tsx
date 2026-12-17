import { useMemo } from 'react'
import { NO_HIGHLIGHT } from '../../hooks/useHighlightTracks.ts'
import { useLiveRoiVisible } from '../../hooks/useLiveRoiVisible.ts'
import { cameraStatusDisplay, isCameraOffline } from '../../lib/cameraDisplay.ts'
import type { Camera } from '../../types/camera.ts'
import LiveStreamVideo from './LiveStreamVideo.tsx'
import VideoFrame from './VideoFrame.tsx'

interface LiveVideoProps {
  /** 지금 크게 보이는 카메라. C-01에 없으면 null */
  camera: Camera | null
  /**
   * 빨강 박스로 보일 track_id. 선택한 이벤트의 대상이고, 지금 보이는 카메라가 그 이벤트의 카메라일 때만 넘긴다
   * 그 밖의 사람은 모두 흰색 박스 (화면설계서 W-01 #14). 라벨("#n", "대상 #n")은 현재 숨김(팀 결정)
   */
  targetTrackId: number | null
  /** 빨강 박스로 보일 track_id 여러 개 (카메라 크게 보기: 이 카메라의 진행 중 이벤트 대상). 있으면 targetTrackId 대신 쓴다 */
  highlightTracks?: ReadonlySet<number>
}

// 실시간 탭 (화면설계서 W-01 #13·#14, Figma 디자인 v0.3). 영상 위에는 LIVE 표시와 실시간 검출 박스(S-02)를 둔다
// 카메라 크게 보기(CameraFocusView)도 같은 큰 영상을 쓴다
// camera_id와 마지막 프레임 시각은 탭 줄 오른쪽에 있다 (EventVideoArea)
// 연결 끊김(offline)이면 LIVE 대신 연결 끊김을 보이고 영상 자리 가운데에도 알린다 (타일과 같은 방식)
// ROI 구역(R-01)·실시간 검출 박스(S-02)는 영상 위, LIVE 표시 아래 층에 그린다
// ROI 구역은 ROI 표시 토글(화면설계서 W-01 #1, 머리줄의 LiveRoiToggle)을 따른다
function LiveVideo({ camera, targetTrackId, highlightTracks }: LiveVideoProps) {
  const offline = isCameraOffline(camera?.status)
  const liveBoxes = useMemo(
    () => ({
      highlight: highlightTracks ?? (targetTrackId == null ? NO_HIGHLIGHT : new Set([targetTrackId])),
    }),
    [targetTrackId, highlightTracks],
  )
  const [showRois] = useLiveRoiVisible()

  return (
    <VideoFrame>
      {/* WHEP 실시간 영상(webrtc_url). 썸네일과 같은 카메라면 연결 하나를 같이 쓴다 */}
      <LiveStreamVideo
        camera={camera}
        idleText="영상 연결 전입니다."
        showRetry
        liveBoxes={liveBoxes}
        showRois={showRois}
      />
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
