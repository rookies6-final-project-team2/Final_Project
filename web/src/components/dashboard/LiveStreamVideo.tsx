import { useEffect, useRef, useState } from 'react'
import { useLiveStream } from '../../hooks/useLiveStream.ts'
import { isCameraOffline } from '../../lib/cameraDisplay.ts'
import { reportLiveStreamFrame } from '../../lib/liveStreams.ts'
import type { Camera } from '../../types/camera.ts'
import CameraOfflineNotice from './CameraOfflineNotice.tsx'

interface LiveStreamVideoProps {
  /** 보여 줄 카메라. C-01에 없으면 null (연결하지 않음) */
  camera: Camera | null
  /** sm 큰 타일·선택 영상, xs 썸네일 */
  size?: 'sm' | 'xs'
  /** webrtc_url이 없을 때 가운데 문구 */
  idleText: string
  /** 실패 시 [다시 연결] 버튼. 썸네일은 칸 전체가 버튼이라 문구만 둔다 */
  showRetry?: boolean
}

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
function LiveStreamVideo({ camera, size = 'sm', idleText, showRetry = false }: LiveStreamVideoProps) {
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
