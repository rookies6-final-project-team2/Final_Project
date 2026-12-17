import { useEffect, useRef } from 'react'
import type { CameraStill } from '../../hooks/useCameraStill.ts'
import { reportLiveStreamFrame } from '../../lib/liveStreams.ts'

interface StillFrameGrabberProps {
  stream: MediaStream
  webrtcUrl: string
  onCaptured: (still: CameraStill) => void
  onError: () => void
}

/**
 * 실시간 영상 스트림의 첫 프레임을 이미지로 잡는다 (W-04 편집 캔버스 배경)
 * 화면에 보이지 않는 <video>에 스트림을 붙이고, 프레임이 그려지면 <canvas>로 옮겨 PNG 주소를 만든다
 * 영상이 그려져야 프레임 콜백이 오므로 display:none 대신 1px·투명으로 둔다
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
    let done = false

    const capture = () => {
      if (done) return
      const { videoWidth: width, videoHeight: height } = video
      if (width <= 0 || height <= 0) return
      done = true
      reportLiveStreamFrame(webrtcUrl, stream)
      const canvas = document.createElement('canvas')
      canvas.width = width
      canvas.height = height
      const context = canvas.getContext('2d')
      if (context == null) return callbacks.current.onError()
      context.drawImage(video, 0, 0, width, height)
      canvas.toBlob((blob) => {
        if (blob == null) return callbacks.current.onError()
        callbacks.current.onCaptured({ url: URL.createObjectURL(blob), width, height, capturedAt: Date.now() })
      }, 'image/png')
    }

    if (typeof video.requestVideoFrameCallback === 'function') {
      const handle = video.requestVideoFrameCallback(capture)
      return () => {
        done = true
        video.cancelVideoFrameCallback(handle)
      }
    }
    video.addEventListener('loadeddata', capture)
    return () => {
      done = true
      video.removeEventListener('loadeddata', capture)
    }
  }, [stream, webrtcUrl])

  return (
    <video
      ref={videoRef}
      autoPlay
      muted
      playsInline
      aria-hidden
      className="pointer-events-none fixed top-0 left-0 size-px opacity-0"
    />
  )
}

export default StillFrameGrabber
