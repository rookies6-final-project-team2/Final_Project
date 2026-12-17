import { useEffect, useRef } from 'react'
import type { CameraStill } from '../../hooks/useCameraStill.ts'
import { reportLiveStreamFrame } from '../../lib/liveStreams.ts'
import { captureStillFrame } from '../../lib/stillFrame.ts'

interface StillFrameGrabberProps {
  stream: MediaStream
  webrtcUrl: string
  onCaptured: (still: CameraStill) => void
  onError: () => void
}

/**
 * 실시간 영상 스트림에서 정지 화면 한 장을 잡는다 (W-04 편집 캔버스 배경)
 * 화면에 보이지 않는 <video>에 스트림을 붙이고, 검은 화면이 아닌 프레임이 오면 PNG 주소를 만든다(lib/stillFrame.ts)
 * - display:none·visibility:hidden이면 프레임을 그리지 않아 프레임 콜백이 오지 않으므로 투명하게만 둔다
 * - 1px처럼 아주 작게 두면 브라우저가 그리기를 줄일 수 있어 작은 타일 크기(160×90)로 화면 왼쪽 위에 둔다
 */
function StillFrameGrabber({ stream, webrtcUrl, onCaptured, onError }: StillFrameGrabberProps) {
  const videoRef = useRef<HTMLVideoElement>(null)
  // 콜백은 바뀌어도 잡기를 다시 시작하지 않는다
  const callbacks = useRef({ onCaptured, onError })
  useEffect(() => {
    callbacks.current = { onCaptured, onError }
  })

  useEffect(() => {
    const video = videoRef.current
    if (video == null) return
    video.srcObject = stream
    // autoPlay만으로는 재생이 늦게 시작되는 경우가 있어 직접 부른다 (muted라 자동 재생 제한에 걸리지 않음)
    void video.play().catch(() => {})
    const abort = new AbortController()

    captureStillFrame(video, abort.signal, () => reportLiveStreamFrame(webrtcUrl, stream))
      .then((frame) => {
        if (abort.signal.aborted) return
        if (frame == null) return callbacks.current.onError()
        callbacks.current.onCaptured({
          url: URL.createObjectURL(frame.blob),
          width: frame.width,
          height: frame.height,
          capturedAt: Date.now(),
        })
      })
      .catch(() => {
        if (!abort.signal.aborted) callbacks.current.onError()
      })

    return () => {
      abort.abort()
      // 스트림은 대시보드 등과 같이 쓰는 연결이라 멈추지 않고 이 <video>에서만 뗀다
      video.srcObject = null
    }
  }, [stream, webrtcUrl])

  return (
    <video
      ref={videoRef}
      autoPlay
      muted
      playsInline
      aria-hidden
      className="pointer-events-none fixed top-0 left-0 h-[90px] w-40 opacity-0"
    />
  )
}

export default StillFrameGrabber
