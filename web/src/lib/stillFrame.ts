/**
 * 실시간 영상 <video>에서 정지 화면 한 장을 잡는다 (W-04 편집 캔버스 배경)
 *
 * WebRTC 수신 영상은 키프레임을 받기 전에 검은 프레임을 먼저 그릴 수 있다. 첫 프레임 콜백에서 바로 잡으면
 * 캡처 시각은 찍히는데 이미지가 검게 나온다. 그래서 프레임마다 작게 줄여 검은 화면인지 보고, 검으면 다음 프레임을 기다린다
 */

/** 검은 화면 판정용으로 줄여 그리는 크기 */
const SAMPLE_WIDTH = 64
const SAMPLE_HEIGHT = 36
/** 줄인 이미지의 모든 픽셀이 RGB 모두 이 값 이하면 검은 화면으로 본다 (영상 압축 잡음 여유) */
const BLANK_MAX_CHANNEL = 12
/** 첫 프레임 뒤 이 시간 동안 검은 화면만 오면 실패로 본다 */
export const BLANK_WAIT_MS = 3000

export interface CapturedFrame {
  blob: Blob
  width: number
  height: number
}

/** 지금 프레임이 (거의) 전부 검은 픽셀인지. 픽셀을 읽지 못하면 검은 화면이 아닌 것으로 본다 */
export function isBlankFrame(source: CanvasImageSource): boolean {
  const canvas = document.createElement('canvas')
  canvas.width = SAMPLE_WIDTH
  canvas.height = SAMPLE_HEIGHT
  const context = canvas.getContext('2d', { willReadFrequently: true })
  if (context == null) return false
  context.drawImage(source, 0, 0, SAMPLE_WIDTH, SAMPLE_HEIGHT)
  const { data } = context.getImageData(0, 0, SAMPLE_WIDTH, SAMPLE_HEIGHT)
  for (let i = 0; i < data.length; i += 4) {
    if (data[i] > BLANK_MAX_CHANNEL || data[i + 1] > BLANK_MAX_CHANNEL || data[i + 2] > BLANK_MAX_CHANNEL) return false
  }
  return true
}

/** 다음 프레임이 화면에 그려질 때까지 기다린다. requestVideoFrameCallback이 없으면 재생 시각이 바뀔 때까지 */
function nextFrame(video: HTMLVideoElement, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) return reject(signal.reason)
    let cancel: () => void
    const onAbort = () => {
      cancel()
      reject(signal.reason)
    }
    const done = () => {
      signal.removeEventListener('abort', onAbort)
      resolve()
    }
    if (typeof video.requestVideoFrameCallback === 'function') {
      const handle = video.requestVideoFrameCallback(done)
      cancel = () => video.cancelVideoFrameCallback(handle)
    } else {
      const start = video.currentTime
      let raf = 0
      const check = () => {
        if (video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA && video.currentTime !== start) done()
        else raf = requestAnimationFrame(check)
      }
      raf = requestAnimationFrame(check)
      cancel = () => cancelAnimationFrame(raf)
    }
    signal.addEventListener('abort', onAbort, { once: true })
  })
}

function toBlob(canvas: HTMLCanvasElement): Promise<Blob | null> {
  return new Promise((resolve) => canvas.toBlob(resolve, 'image/png'))
}

/**
 * 검은 화면이 아닌 첫 프레임을 원본 크기 PNG로 잡는다
 * - onFirstFrame: 크기가 있는 첫 프레임이 그려지면 한 번 부른다(연결이 재생 중임을 알림)
 * - 첫 프레임 뒤 BLANK_WAIT_MS 동안 검은 화면만 오면 null
 * - signal이 끊기면 AbortError로 거부한다
 */
export async function captureStillFrame(
  video: HTMLVideoElement,
  signal: AbortSignal,
  onFirstFrame?: () => void,
): Promise<CapturedFrame | null> {
  let deadline: number | null = null
  for (;;) {
    await nextFrame(video, signal)
    const { videoWidth: width, videoHeight: height } = video
    if (width <= 0 || height <= 0) continue
    if (deadline == null) {
      deadline = performance.now() + BLANK_WAIT_MS
      onFirstFrame?.()
    }
    if (!isBlankFrame(video)) {
      const canvas = document.createElement('canvas')
      canvas.width = width
      canvas.height = height
      const context = canvas.getContext('2d')
      if (context == null) return null
      context.drawImage(video, 0, 0, width, height)
      const blob = await toBlob(canvas)
      return blob == null ? null : { blob, width, height }
    }
    if (performance.now() >= deadline) return null
  }
}
