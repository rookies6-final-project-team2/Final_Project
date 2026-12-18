// 카메라별 실시간 영상 연결 저장소. 같은 WHEP 주소(=같은 카메라)는 연결 하나를 같이 쓴다
// 큰 타일·썸네일·크게 보기가 같은 카메라를 동시에 보여도 연결은 하나이고, 같은 MediaStream을 각 <video>에 붙인다
// 보는 곳이 모두 사라지면 RELEASE_DELAY_MS 뒤에 닫는다. 2×2 ↔ 선택 상태 전환(타일 → 썸네일·크게 보기)처럼
// 바로 다시 보는 경우 끊지 않고 이어 쓰기 위해서다. 연결 끊김(offline)이면 closeLiveStreamNow로 바로 닫는다
import { closeWhepSession, openWhepSession, WhepError, type WhepSession } from './whep.ts'

/**
 * 연결 단위 상태. connecting 연결 중, playing 재생 중, failed 실패(뒤에서 재연결 중)
 * playing은 이 연결을 붙인 <video> 중 하나라도 첫 프레임을 실제로 그렸을 때다 (reportLiveStreamFrame)
 * 트랙 unmute는 패킷이 들어왔다는 뜻일 뿐이라 쓰지 않는다 (디코딩 전이거나 디코딩하지 못하는 스트림일 수 있음)
 * 화면에 영상을 보일지는 <video>마다 따로 정한다: 새로 붙은 <video>는 자기 첫 프레임을 그리기 전까지
 * 연결이 playing이어도 "연결 중"으로 보인다 (LiveStreamVideo)
 */
export type LiveStreamState = 'connecting' | 'playing' | 'failed'

export interface LiveStreamSnapshot {
  state: LiveStreamState
  /** 연결이 열린 뒤의 스트림. 재생 전에도 <video>에 미리 붙여 둔다 */
  stream: MediaStream | null
}

/** 보는 곳이 모두 사라진 뒤 연결을 닫기까지 기다리는 시간 */
const RELEASE_DELAY_MS = 3_000
/**
 * 연결이 열린 뒤 이 시간 안에 어느 <video>도 첫 프레임을 그리지 못하면 실패로 본다 (예: 브라우저가 디코딩하지 못하는 스트림)
 * 브라우저 탭이 뒤에 있으면 프레임을 그리지 않으므로, 그동안은 실패로 보지 않고 다시 기다린다
 */
const FIRST_FRAME_TIMEOUT_MS = 10_000
/** disconnected 또는 프레임 끊김(mute)이 이 시간 넘게 이어지면 실패로 본다 */
const STALL_TIMEOUT_MS = 5_000
/** 재연결 간격: 2s → 4s → 8s → 16s → 30s(상한), ±20% 흔들기. 재생에 성공하면 처음으로 */
const RETRY_BASE_MS = 2_000
const RETRY_MAX_MS = 30_000
/** 429인데 Retry-After가 없을 때 최소 대기 시간 */
const RATE_LIMIT_MIN_MS = 10_000

export const CONNECTING_SNAPSHOT: LiveStreamSnapshot = { state: 'connecting', stream: null }

interface Entry {
  url: string
  refs: number
  listeners: Set<() => void>
  snapshot: LiveStreamSnapshot
  session: WhepSession | null
  /** 연결 시도마다 1씩 올린다. 끝난 시도의 늦은 결과를 버리는 데 쓴다 */
  generation: number
  abort: AbortController | null
  /** 연속 실패 횟수 (재연결 간격 계산) */
  attempt: number
  /** 실패한 뒤 재연결하는 동안에는 "연결 중"으로 돌아가지 않고 실패 표시를 유지한다 */
  failedShown: boolean
  retryTimer: ReturnType<typeof setTimeout> | null
  releaseTimer: ReturnType<typeof setTimeout> | null
  watchTimer: ReturnType<typeof setTimeout> | null
}

const entries = new Map<string, Entry>()

function setSnapshot(entry: Entry, snapshot: LiveStreamSnapshot) {
  if (entry.snapshot.state === snapshot.state && entry.snapshot.stream === snapshot.stream) return
  entry.snapshot = snapshot
  entry.listeners.forEach((listener) => listener())
}

function clearTimer(timer: ReturnType<typeof setTimeout> | null) {
  if (timer != null) clearTimeout(timer)
}

/**
 * 지금 연결(진행 중인 시도 포함)을 닫고 세션 종료를 알린다
 * 세션은 바로 이 entry에서 떼어 낸다. DELETE 응답을 기다리는 동안(최대 1초) 같은 카메라를 다시 보면
 * 닫히는 연결을 이어 쓰지 않고 새 연결을 만든다 (dispose는 entry도 바로 지운다)
 * wait: false는 페이지를 떠날 때. DELETE를 기다리지 않고 바로 닫는다 (closeWhepSession)
 */
function closeSession(entry: Entry, wait = true) {
  entry.generation += 1
  entry.abort?.abort()
  entry.abort = null
  clearTimer(entry.watchTimer)
  entry.watchTimer = null
  const session = entry.session
  entry.session = null
  if (session == null) return
  session.pc.onconnectionstatechange = null
  session.track.onmute = null
  session.track.onunmute = null
  session.track.onended = null
  closeWhepSession(session.pc, session.sessionUrl, { wait })
}

function dispose(entry: Entry) {
  closeSession(entry)
  clearTimer(entry.retryTimer)
  clearTimer(entry.releaseTimer)
  entry.retryTimer = null
  entry.releaseTimer = null
  if (entries.get(entry.url) === entry) entries.delete(entry.url)
}

function retryDelay(entry: Entry, error: unknown): number {
  const base = Math.min(RETRY_BASE_MS * 2 ** entry.attempt, RETRY_MAX_MS)
  const delay = Math.min(base * (0.8 + Math.random() * 0.4), RETRY_MAX_MS)
  if (error instanceof WhepError && error.status === 429) {
    return Math.max(delay, error.retryAfterMs ?? RATE_LIMIT_MIN_MS)
  }
  return delay
}

function fail(entry: Entry, error: unknown) {
  closeSession(entry)
  entry.failedShown = true
  setSnapshot(entry, { state: 'failed', stream: null })
  const delay = retryDelay(entry, error)
  entry.attempt += 1
  clearTimer(entry.retryTimer)
  entry.retryTimer = setTimeout(() => {
    entry.retryTimer = null
    void connect(entry)
  }, delay)
}

/** 첫 프레임 대기·끊김 감시 타이머. 시간 안에 풀리지 않으면 실패 처리 */
function watch(entry: Entry, generation: number, ms: number, reason: string) {
  clearTimer(entry.watchTimer)
  entry.watchTimer = setTimeout(() => {
    entry.watchTimer = null
    if (entry.generation === generation) fail(entry, new Error(reason))
  }, ms)
}

/** 첫 프레임 대기. 탭이 뒤에 있으면 <video>가 프레임을 그리지 않으므로 실패로 보지 않고 다시 기다린다 */
function watchFirstFrame(entry: Entry, generation: number) {
  clearTimer(entry.watchTimer)
  entry.watchTimer = setTimeout(() => {
    entry.watchTimer = null
    if (entry.generation !== generation || entry.snapshot.state === 'playing') return
    if (document.visibilityState === 'hidden') watchFirstFrame(entry, generation)
    else fail(entry, new Error('첫 프레임 없음'))
  }, FIRST_FRAME_TIMEOUT_MS)
}

function markPlaying(entry: Entry, stream: MediaStream) {
  unwatch(entry)
  entry.attempt = 0
  entry.failedShown = false
  setSnapshot(entry, { state: 'playing', stream })
}

function unwatch(entry: Entry) {
  clearTimer(entry.watchTimer)
  entry.watchTimer = null
}

async function connect(entry: Entry) {
  closeSession(entry)
  clearTimer(entry.retryTimer)
  entry.retryTimer = null
  const generation = entry.generation
  const abort = new AbortController()
  entry.abort = abort
  if (!entry.failedShown) setSnapshot(entry, CONNECTING_SNAPSHOT)

  let session: WhepSession
  try {
    session = await openWhepSession(entry.url, abort.signal)
  } catch (error) {
    if (entry.generation === generation) fail(entry, error)
    return
  }
  // 기다리는 동안 닫혔거나 다시 시도했으면 이 연결은 버린다
  if (entry.generation !== generation) {
    closeWhepSession(session.pc, session.sessionUrl, { wait: true })
    return
  }
  entry.abort = null
  entry.session = session
  const { pc, track, stream } = session

  // 재생 중 패킷이 끊기면(송출 중단 등) 잠시 기다렸다가 다시 연결한다. 다시 들어오면 감시를 푼다
  // 재생 전 unmute는 재생 중으로 보지 않는다 (첫 프레임은 <video>가 그렸을 때, reportLiveStreamFrame)
  track.onmute = () => {
    if (entry.snapshot.state === 'playing') watch(entry, generation, STALL_TIMEOUT_MS, '영상 끊김')
  }
  track.onunmute = () => {
    if (entry.snapshot.state === 'playing') unwatch(entry)
  }
  track.onended = () => fail(entry, new Error('트랙 종료'))
  pc.onconnectionstatechange = () => {
    switch (pc.connectionState) {
      case 'failed':
      case 'closed':
        fail(entry, new Error(`연결 ${pc.connectionState}`))
        break
      case 'disconnected':
        watch(entry, generation, STALL_TIMEOUT_MS, '연결 끊김')
        break
      case 'connected':
        // 끊김 감시를 풀고, 아직 첫 프레임 전이면 첫 프레임 대기로 되돌린다
        if (entry.snapshot.state === 'playing') unwatch(entry)
        else watchFirstFrame(entry, generation)
        break
    }
  }

  setSnapshot(entry, { state: entry.failedShown ? 'failed' : 'connecting', stream })
  watchFirstFrame(entry, generation)
}

/**
 * 이 연결을 붙인 <video>가 첫 프레임을 실제로 그렸을 때 부른다. 연결이 재생 중이 되고 재연결 간격이 처음으로 돌아간다
 * 지난 연결의 스트림이면 무시한다
 */
export function reportLiveStreamFrame(url: string, stream: MediaStream): void {
  const entry = entries.get(url)
  if (entry == null || entry.session?.stream !== stream || entry.snapshot.state === 'playing') return
  markPlaying(entry, stream)
}

/**
 * 이 주소의 연결을 보기 시작한다. 처음 보는 곳이면 연결하고, 닫히기를 기다리던 연결이면 이어 쓴다
 * 돌려준 함수를 부르면 보기를 끝낸다 (마지막이면 RELEASE_DELAY_MS 뒤 닫음)
 */
export function subscribeLiveStream(url: string, listener: () => void): () => void {
  let entry = entries.get(url)
  if (entry == null) {
    entry = {
      url,
      refs: 0,
      listeners: new Set(),
      snapshot: CONNECTING_SNAPSHOT,
      session: null,
      generation: 0,
      abort: null,
      attempt: 0,
      failedShown: false,
      retryTimer: null,
      releaseTimer: null,
      watchTimer: null,
    }
    entries.set(url, entry)
    void connect(entry)
  }
  const current = entry
  clearTimer(current.releaseTimer)
  current.releaseTimer = null
  current.refs += 1
  current.listeners.add(listener)

  return () => {
    current.listeners.delete(listener)
    current.refs -= 1
    if (current.refs > 0) return
    current.releaseTimer = setTimeout(() => dispose(current), RELEASE_DELAY_MS)
  }
}

export function getLiveStreamSnapshot(url: string): LiveStreamSnapshot {
  return entries.get(url)?.snapshot ?? CONNECTING_SNAPSHOT
}

/** [다시 연결]: 재연결 간격을 처음으로 돌리고 바로 연결한다. 그동안은 "연결 중"으로 보인다 */
export function retryLiveStream(url: string): void {
  const entry = entries.get(url)
  if (entry == null) return
  entry.attempt = 0
  entry.failedShown = false
  void connect(entry)
}

/**
 * 연결 끊김(offline) 등으로 보지 않게 된 연결을 기다리지 않고 바로 닫는다
 * 아직 보는 곳이 남아 있으면 닫지 않는다 (같은 카메라는 같은 상태를 받으므로 보통 모두 함께 빠진다)
 */
export function closeLiveStreamNow(url: string): void {
  const entry = entries.get(url)
  if (entry != null && entry.refs === 0) dispose(entry)
}

// 페이지를 떠날 때(새로고침·닫기·뒤로 가기) 모든 연결을 닫고 세션 종료를 알린다
// 뒤로 가기 캐시(bfcache)로 페이지가 그대로 돌아오면 보던 연결을 다시 연다
if (typeof window !== 'undefined') {
  window.addEventListener('pagehide', () => {
    entries.forEach((entry) => {
      // 기다릴 수 없으므로 keepalive DELETE만 보내고 바로 닫는다
      closeSession(entry, false)
      clearTimer(entry.retryTimer)
      entry.retryTimer = null
    })
  })
  window.addEventListener('pageshow', (event) => {
    if (!event.persisted) return
    entries.forEach((entry) => {
      entry.attempt = 0
      entry.failedShown = false
      void connect(entry)
    })
  })
}
