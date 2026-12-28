import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useLiveStream } from '../../hooks/useLiveStream.ts'
import { isCameraOffline } from '../../lib/cameraDisplay.ts'
import { reportLiveStreamFrame } from '../../lib/liveStreams.ts'
import type { Camera } from '../../types/camera.ts'
import CameraOfflineNotice from './CameraOfflineNotice.tsx'
import LiveBoxOverlay from './LiveBoxOverlay.tsx'
import LiveRoiOverlay from './LiveRoiOverlay.tsx'

interface LiveStreamVideoProps {
  /** 보여 줄 카메라. C-01에 없으면 null (연결하지 않음) */
  camera: Camera | null
  /** sm 큰 타일·선택 영상, xs 썸네일 */
  size?: 'sm' | 'xs'
  /** webrtc_url이 없을 때 가운데 문구 */
  idleText: string
  /** 실패 시 [다시 연결] 버튼. 썸네일은 칸 전체가 버튼이라 문구만 둔다 */
  showRetry?: boolean
  /**
   * 실시간 검출 박스(S-02)를 그릴 때. highlight는 빨강 박스로 보일 track_id (라벨은 현재 숨김)
   * 영상이 실제로 보일 때만 그린다 (연결 중·실패·연결 끊김에는 그리지 않음). 썸네일은 넘기지 않는다
   */
  liveBoxes?: { highlight: ReadonlySet<number> }
  /** ROI 구역(R-01)을 그릴 때 true (대시보드 ROI 표시 토글). 영상이 실제로 보일 때만 그린다. 썸네일은 넘기지 않는다 */
  showRois?: boolean
  /** 영상이 실제로 보일 때만 맨 위에 올릴 표시 (LIVE). 연결 중·실패·연결 끊김에는 그리지 않는다 */
  playingBadge?: ReactNode
}

/** 첫 프레임 전 영상 크기를 모를 때 쓰는 비율 (16:9) */
const DEFAULT_VIDEO_SIZE = { width: 16, height: 9 }

// 카메라 실시간 영상 자리 (화면설계서 W-01 #2·#13·#17, 6장 영상 연결 실패)
// 부모의 relative 상자를 가득 채운다. 칩·배지 등 오버레이는 부모가 이 위에 올린다
// - 연결 끊김(offline): 연결하지 않고(연결 중이면 바로 끊고) 가운데에 연결 끊김 표시
// - webrtc_url 없음: 연결하지 않고 idleText
// - 연결 중 / 실패: 가운데 문구(실패는 [다시 연결]). 실패해도 뒤에서 간격을 늘려 가며 다시 연결한다
// 영상은 object-contain으로 비율을 지킨다. 같은 카메라는 연결 하나를 같이 쓴다 (lib/liveStreams.ts)
// 영상을 보일지는 이 <video>가 첫 프레임을 실제로 그렸는지로 <video>마다 따로 정한다
//  - 연결을 같이 써도 새로 붙은 <video>(화면 전환, 다른 페이지에서 돌아옴)는 첫 프레임 전까지 검은 화면이라
//    그동안은 "영상을 연결하는 중입니다."를 보인다
//  - 첫 프레임을 그리면 연결에도 알려(reportLiveStreamFrame) 연결 단위의 재생 중·10초 실패 판단에 쓴다
function LiveStreamVideo({
  camera,
  size = 'sm',
  idleText,
  showRetry = false,
  liveBoxes,
  showRois = false,
  playingBadge,
}: LiveStreamVideoProps) {
  const offline = isCameraOffline(camera?.status)
  const webrtcUrl = camera?.webrtc_url ?? null
  const { state, stream, retry } = useLiveStream(webrtcUrl, !offline)
  const videoRef = useRef<HTMLVideoElement>(null)
  // 이 <video>가 첫 프레임을 그린 스트림. 스트림이 바뀌면(재연결) 다시 그릴 때까지 영상을 숨긴다
  const [renderedStream, setRenderedStream] = useState<MediaStream | null>(null)
  const rendered = stream != null && renderedStream === stream

  useEffect(() => {
    const video = videoRef.current
    if (video == null) return
    if (video.srcObject !== stream) video.srcObject = stream
    if (stream == null || webrtcUrl == null) return

    let done = false
    const onFirstFrame = () => {
      if (done) return
      done = true
      setRenderedStream(stream)
      reportLiveStreamFrame(webrtcUrl, stream)
    }
    // requestVideoFrameCallback: 프레임이 화면에 그려질 때 불린다. 없는 브라우저는 loadeddata(첫 프레임 준비)로 대신한다
    if (typeof video.requestVideoFrameCallback === 'function') {
      const handle = video.requestVideoFrameCallback(onFirstFrame)
      return () => {
        done = true
        video.cancelVideoFrameCallback(handle)
      }
    }
    video.addEventListener('loadeddata', onFirstFrame)
    return () => {
      done = true
      video.removeEventListener('loadeddata', onFirstFrame)
    }
  }, [stream, webrtcUrl])

  // 영상 원본 크기 (박스 오버레이의 object-contain 여백 맞춤용). 해상도가 바뀌면 resize 이벤트로 다시 읽는다
  // 연결 상태 판단에는 쓰지 않는다
  const [videoSize, setVideoSize] = useState<{ width: number; height: number } | null>(null)
  useEffect(() => {
    const video = videoRef.current
    if (video == null) return
    const read = () => {
      const { videoWidth: width, videoHeight: height } = video
      if (width <= 0 || height <= 0) return
      setVideoSize((prev) => (prev?.width === width && prev.height === height ? prev : { width, height }))
    }
    // 새 <video>는 스트림을 붙인 뒤 loadedmetadata가 오므로 처음 값도 이벤트로 읽는다
    video.addEventListener('loadedmetadata', read)
    video.addEventListener('resize', read)
    return () => {
      video.removeEventListener('loadedmetadata', read)
      video.removeEventListener('resize', read)
    }
    // <video>는 offline이 아닐 때만 있으므로 offline이 바뀌면 다시 붙인다
  }, [offline])

  if (offline) return <CameraOfflineNotice status={camera?.status ?? null} size={size} />

  const message =
    webrtcUrl == null
      ? idleText
      : state === 'failed'
        ? '영상을 불러오지 못했습니다.'
        : rendered
          ? null
          : '영상을 연결하는 중입니다.'

  return (
    <>
      {/* 첫 프레임 전에는 투명하게만 둔다. visibility: hidden이면 프레임을 그리지 않아 첫 프레임 콜백이 오지 않을 수 있다 */}
      <video
        ref={videoRef}
        autoPlay
        muted
        playsInline
        aria-hidden={!rendered}
        className={`absolute inset-0 size-full object-contain ${rendered ? '' : 'opacity-0'}`}
      />
      {/* ROI 구역은 검출 박스 아래 층 */}
      {showRois && camera != null && rendered && (
        <LiveRoiOverlay cameraId={camera.camera_id} videoSize={videoSize ?? DEFAULT_VIDEO_SIZE} />
      )}
      {liveBoxes != null && camera != null && rendered && (
        <LiveBoxOverlay
          cameraId={camera.camera_id}
          highlight={liveBoxes.highlight}
          videoSize={videoSize ?? DEFAULT_VIDEO_SIZE}
        />
      )}
      {message == null && playingBadge}
      {message != null && (
        <span className="absolute inset-0 flex flex-col items-center justify-center gap-3 px-4 text-center">
          <span className={`text-faint ${size === 'sm' ? 'text-sm' : 'text-xs'}`}>{message}</span>
          {showRetry && webrtcUrl != null && state === 'failed' && (
            <button
              type="button"
              onClick={retry}
              className="h-8 rounded-full border border-line2 px-4 text-xs font-bold text-ivory hover:bg-line"
            >
              다시 연결
            </button>
          )}
        </span>
      )}
    </>
  )
}

export default LiveStreamVideo
