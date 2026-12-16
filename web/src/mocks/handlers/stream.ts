import { sse } from 'msw'
import { streamExtras } from '../fixtures/streamExtras.ts'
import { onSseClose } from './onSseClose.ts'
// 출처: docs/interface/mock/api/sse_stream.txt를 바이트 그대로 복사한 파일 (npm run mock:sync)
// 웹 빌드가 web/ 밖 파일에 기대지 않도록 복사본을 쓴다. 원본이 바뀌면 npm run mock:sync로 다시 복사한다
import sseStreamRaw from '../fixtures/sse_stream.txt?raw'

const BASE = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

/** 메시지 사이 간격. 화면 확인용 값 (실제 서버는 상태가 바뀔 때마다 보낸다) */
const SEND_INTERVAL_MS = 3_000
/** 연결 유지 ping 간격 (API 설계서 4장 30초) */
const PING_INTERVAL_MS = 30_000

/**
 * 화면 확인용 옵션: 페이지 주소에 ?mock_sse=drop이 있으면 마지막 메시지 이 시간 뒤 스트림을 한 번 닫는다
 * 헤더의 "실시간 연결 끊김 · 재연결 중" 표시와 재연결 뒤 updated_since 재조회를 확인하는 용도
 */
const DROP_AFTER_MS = 5_000
/** drop 옵션일 때 브라우저가 다시 붙기까지의 시간 (SSE retry) */
const DROP_RETRY_MS = 5_000
/** 페이지를 불러온 뒤 한 번만 닫는다 (재연결한 스트림까지 닫으면 끊김이 반복된다) */
let dropped = false

/** mock이 보내는 이벤트 이름과 data(문자열 그대로) */
type StreamEvents = {
  message: string
  'camera.status': string
  'event.created': string
  'event.updated': string
  'event.reviewed': string
  ping: string
}

interface StreamMessage {
  id: string
  event: keyof StreamEvents
  /** data 줄 그대로 (JSON을 다시 만들지 않는다) */
  prepare: () => string
}

/** text/event-stream 본문을 메시지로 나눈다. 빈 줄이 메시지 구분, 같은 메시지의 data 여러 줄은 \n으로 잇는다 */
function parseStream(raw: string): StreamMessage[] {
  return raw
    .replace(/\r\n?/g, '\n')
    .split(/\n{2,}/)
    .map((block) => {
      let id = ''
      let event = 'message' as keyof StreamEvents
      const data: string[] = []
      for (const line of block.split('\n')) {
        if (line === '' || line.startsWith(':')) continue
        const colon = line.indexOf(':')
        const field = colon < 0 ? line : line.slice(0, colon)
        const value = colon < 0 ? '' : line.slice(colon + 1).replace(/^ /, '')
        if (field === 'id') id = value
        else if (field === 'event') event = value as keyof StreamEvents
        else if (field === 'data') data.push(value)
      }
      const text = data.join('\n')
      return { id, event, prepare: () => text }
    })
    .filter((m) => m.id !== '' || m.event !== 'message')
}

/** 파일 메시지(id 1~9) 뒤에 화면 확인용 추가 메시지(id 10~12) */
const messages: StreamMessage[] = [...parseStream(sseStreamRaw), ...streamExtras]

// S-01 GET /stream mock (API 설계서 4장)
// 연결되면 메시지를 차례로 보내고, 다 보낸 뒤에는 ping만 보낸다
// 브라우저가 Last-Event-ID로 다시 붙으면 그 다음 id부터 이어 보낸다(버퍼 재전송 흉내)
export const streamHandlers = [
  sse<StreamEvents>(`${BASE}/stream`, ({ client, request }) => {
    const timers: ReturnType<typeof setTimeout>[] = []
    const later = (ms: number, fn: () => void) => timers.push(setTimeout(fn, ms))
    let pingTimer: ReturnType<typeof setInterval> | undefined
    // 연결이 닫히면(EventSource.close, StrictMode 이중 연결 등) 예약한 전송을 모두 취소 (onSseClose.ts)
    onSseClose(client, request, () => {
      timers.forEach(clearTimeout)
      clearInterval(pingTimer)
    })

    const lastEventId = request.headers.get('last-event-id')
    const resumeIndex =
      lastEventId == null ? 0 : messages.findIndex((m) => m.id === lastEventId) + 1
    const pending = messages.slice(Math.max(resumeIndex, 0))

    const drop = !dropped && new URLSearchParams(location.search).get('mock_sse') === 'drop'
    if (drop) client.send({ retry: DROP_RETRY_MS })

    pending.forEach((message, i) => {
      later(SEND_INTERVAL_MS * (i + 1), () => {
        client.send({ id: message.id, event: message.event, data: message.prepare() })
      })
    })

    const lastAt = SEND_INTERVAL_MS * pending.length
    later(lastAt, () => {
      pingTimer = setInterval(() => client.send({ event: 'ping', data: '{}' }), PING_INTERVAL_MS)
    })
    if (drop) {
      later(lastAt + DROP_AFTER_MS, () => {
        dropped = true
        clearInterval(pingTimer)
        client.close()
      })
    }
  }),
]
