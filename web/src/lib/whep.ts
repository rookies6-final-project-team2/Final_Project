// WHEP(WebRTC-HTTP Egress Protocol) 연결 한 번 (영상 스트림 명세서 3장, API 설계서 5장 C-01 webrtc_url)
// 받기 전용(recvonly) 비디오만 연다. 오디오는 받지 않는다
// ICE 후보는 다 모은 뒤 offer에 담아 POST 한 번으로 보낸다 (trickle PATCH 없음)
//  - STUN 서버 없이 받기만 하므로 수집이 곧 끝나고, PATCH가 없어 요청 수 제한(429)에 덜 걸린다
//  - MediaMTX는 서버 후보를 answer에 모두 담아 보내므로 서버 쪽 trickle도 필요 없다
// TODO(화면설계서 8장 #2 WHEP 인증, 12/28 예정): 인증 방식이 정해지면 POST·DELETE에 적용한다. 지금은 인증 없이 연결

/** ICE 후보 수집을 기다리는 최대 시간. 넘으면 그때까지 모은 후보로 보낸다 */
const ICE_GATHERING_TIMEOUT_MS = 2_000

/** WHEP 요청이 HTTP 오류로 끝났을 때. 429면 retryAfterMs(Retry-After)를 함께 둔다 */
export class WhepError extends Error {
  readonly status: number
  readonly retryAfterMs: number | null

  constructor(status: number, retryAfterMs: number | null) {
    super(`WHEP 요청 실패 (HTTP ${status})`)
    this.name = 'WhepError'
    this.status = status
    this.retryAfterMs = retryAfterMs
  }
}

export interface WhepSession {
  pc: RTCPeerConnection
  /** 받은 비디오 트랙 하나를 담은 스트림. 여러 <video>에 같이 붙일 수 있다 */
  stream: MediaStream
  track: MediaStreamTrack
  /** 세션 주소(Location). 서버가 주지 않았거나 읽을 수 없으면(CORS) null */
  sessionUrl: string | null
}

/** Retry-After: 초 또는 HTTP 날짜 */
function parseRetryAfter(value: string | null): number | null {
  if (value == null) return null
  const seconds = Number(value)
  if (Number.isFinite(seconds)) return Math.max(0, seconds * 1000)
  const date = Date.parse(value)
  return Number.isNaN(date) ? null : Math.max(0, date - Date.now())
}

function waitIceGathering(pc: RTCPeerConnection): Promise<void> {
  if (pc.iceGatheringState === 'complete') return Promise.resolve()
  return new Promise((resolve) => {
    const done = () => {
      clearTimeout(timer)
      pc.removeEventListener('icegatheringstatechange', onChange)
      resolve()
    }
    const onChange = () => {
      if (pc.iceGatheringState === 'complete') done()
    }
    const timer = setTimeout(done, ICE_GATHERING_TIMEOUT_MS)
    pc.addEventListener('icegatheringstatechange', onChange)
  })
}

/**
 * webrtcUrl에 offer를 POST하고 answer를 적용한다. 실패하면 연결을 닫고 오류를 던진다
 * 세션 주소(Location)는 상대 경로로 온다(로컬 /cam1/whep/<세션>, AWS nginx /webrtc/cam1/whep/<세션>).
 * WHEP 주소 기준으로 풀어 두 경우 모두 맞게 한다
 */
export async function openWhepSession(webrtcUrl: string, signal: AbortSignal): Promise<WhepSession> {
  const pc = new RTCPeerConnection()
  /** answer 적용 실패 시 세션 정리(DELETE 뒤 닫기)를 closeWhepSession에 맡겼는지 */
  let handedOff = false
  try {
    const transceiver = pc.addTransceiver('video', { direction: 'recvonly' })
    const track = transceiver.receiver.track
    const stream = new MediaStream([track])

    await pc.setLocalDescription(await pc.createOffer())
    await waitIceGathering(pc)
    signal.throwIfAborted()

    const res = await fetch(webrtcUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/sdp' },
      body: pc.localDescription?.sdp ?? '',
      signal,
    })
    if (!res.ok) throw new WhepError(res.status, parseRetryAfter(res.headers.get('Retry-After')))

    const answer = await res.text()
    const location = res.headers.get('Location')
    const sessionUrl = location ? new URL(location, webrtcUrl).href : null
    try {
      await pc.setRemoteDescription({ type: 'answer', sdp: answer })
    } catch (error) {
      handedOff = true
      closeWhepSession(pc, sessionUrl, { wait: true })
      throw error
    }
    return { pc, stream, track, sessionUrl }
  } catch (error) {
    if (!handedOff) pc.close()
    throw error
  }
}

/** 평소 정리에서 DELETE 응답을 기다리는 최대 시간. 넘으면 응답과 상관없이 연결을 닫는다 */
const DELETE_WAIT_MS = 1_000

/**
 * 세션 종료 알림(DELETE). 결과는 모두 무시하고, 끝나면(성공·실패·오류 모두) 풀리는 Promise를 돌려준다
 *  - 404(이미 닫힌 세션)를 포함한 HTTP 오류와 네트워크 오류 모두 조용히 넘어간다 (pc.close()로 서버도 곧 세션을 정리한다)
 *  - 페이지를 떠날 때(pagehide)도 보내지도록 keepalive
 */
function deleteWhepSession(sessionUrl: string | null): Promise<void> {
  if (sessionUrl == null) return Promise.resolve()
  return fetch(sessionUrl, { method: 'DELETE', keepalive: true }).then(
    () => {},
    () => {},
  )
}

/**
 * 세션을 끝낸다. DELETE를 먼저 보내고 연결(pc)을 닫는다
 *  - wait: true (평소 정리): DELETE 응답을 최대 DELETE_WAIT_MS 기다린 뒤 닫는다.
 *    다른 출처면 DELETE 앞에 사전 요청(OPTIONS)이 먼저 나가므로, 바로 닫으면 서버가 연결 종료를 먼저 받아
 *    세션을 지우고 DELETE는 404가 된다. 응답이 늦거나 실패해도 시간이 지나면 무조건 닫는다
 *  - wait: false (페이지를 떠날 때): 기다릴 수 없으므로 keepalive DELETE만 보내고 바로 닫는다
 * 부른 쪽은 이 세션을 더 쓰지 않는다. 기다리는 동안 같은 카메라를 다시 보면 새 연결을 만든다
 */
export function closeWhepSession(
  pc: RTCPeerConnection,
  sessionUrl: string | null,
  { wait }: { wait: boolean },
): void {
  const deleted = deleteWhepSession(sessionUrl)
  if (!wait || sessionUrl == null) {
    pc.close()
    return
  }
  let closed = false
  const close = () => {
    if (closed) return
    closed = true
    clearTimeout(timer)
    pc.close()
  }
  const timer = setTimeout(close, DELETE_WAIT_MS)
  void deleted.then(close)
}
