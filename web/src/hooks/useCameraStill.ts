import { useEffect, useState } from 'react'
import { isCameraOffline } from '../lib/cameraDisplay.ts'
import { retryLiveStream } from '../lib/liveStreams.ts'
import type { Camera } from '../types/camera.ts'
import { useLiveStream } from './useLiveStream.ts'

/** 첫 프레임을 이 시간 안에 받지 못하면 실패로 본다 (실시간 영상 연결 실패 판단과 같은 10초) */
const CAPTURE_TIMEOUT_MS = 10_000

export interface CameraStill {
  url: string
  width: number
  height: number
  /** 캡처한 시각 (epoch ms) */
  capturedAt: number
}

/**
 * capturing: 정지 화면을 잡는 중 / ready: 잡음 / failed: 연결·캡처 실패 /
 * unavailable: 실시간 영상이 없음(webrtc_url 없음, 연결 끊김) / waiting: 카메라 목록을 기다리는 중
 */
export type CameraStillStatus = 'waiting' | 'capturing' | 'ready' | 'failed' | 'unavailable'

/**
 * W-04 편집 캔버스 배경: 실시간 영상(WHEP) 한 프레임을 잡아 정지 화면으로 쓴다 (2026-12-17 결정)
 * - 잡는 동안만 연결을 보고(useLiveStream), 잡으면 연결을 놓는다. [새로 고침]이면 다시 잡는다
 * - 실패하거나 영상이 없으면 이전 정지 화면이 있으면 그대로, 없으면 어두운 바탕
 * - 실제 캡처는 stream을 붙인 숨은 <video>가 한다(StillFrameGrabber). 여기서는 상태만 들고 있다
 * camera가 undefined면 카메라 목록(C-01)을 기다리는 중
 */
export function useCameraStill(camera: Camera | null | undefined) {
  const offline = isCameraOffline(camera?.status)
  const webrtcUrl = camera?.webrtc_url ?? null
  const unavailable = camera !== undefined && (webrtcUrl == null || offline)

  const [attempt, setAttempt] = useState(0)
  const [capturing, setCapturing] = useState(true)
  const [failed, setFailed] = useState(false)
  const [still, setStill] = useState<CameraStill | null>(null)

  const active = capturing && camera != null && !unavailable
  const live = useLiveStream(active ? webrtcUrl : null, !offline)

  // 연결이 실패로 바뀌면 잡기를 멈춘다 (렌더 중에 맞춤)
  if (active && live.state === 'failed') {
    setCapturing(false)
    setFailed(true)
  }

  // 첫 프레임을 오래 받지 못하면 실패
  useEffect(() => {
    if (!active) return
    const timer = setTimeout(() => {
      setCapturing(false)
      setFailed(true)
    }, CAPTURE_TIMEOUT_MS)
    return () => clearTimeout(timer)
  }, [active, attempt])

  // 바꾼 이미지 주소는 놓는다
  useEffect(() => {
    if (still == null) return
    return () => URL.revokeObjectURL(still.url)
  }, [still])

  const status: CameraStillStatus =
    camera === undefined
      ? 'waiting'
      : unavailable
        ? 'unavailable'
        : active
          ? 'capturing'
          : failed
            ? 'failed'
            : 'ready'

  return {
    still,
    status,
    /** 숨은 <video>에 붙일 스트림 (잡는 중일 때만) */
    stream: active ? live.stream : null,
    webrtcUrl,
    attempt,
    onCaptured: (next: CameraStill) => {
      setStill(next)
      setCapturing(false)
      setFailed(false)
    },
    onCaptureError: () => {
      setCapturing(false)
      setFailed(true)
    },
    /** [새로 고침] */
    refresh: () => {
      // 실패한 연결이 아직 남아 있으면(닫히기 전) 다시 연결해야 실패 상태를 그대로 받지 않는다
      if (webrtcUrl != null) retryLiveStream(webrtcUrl)
      setAttempt((n) => n + 1)
      setCapturing(true)
      setFailed(false)
    },
  }
}
