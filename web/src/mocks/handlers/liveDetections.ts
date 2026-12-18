import { sse } from 'msw'
import { mockLiveDetections } from '../fixtures/liveDetections.ts'
import { onSseClose } from './onSseClose.ts'

const BASE = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

/** 전송 주기 (API 설계서 4.1 초기값 초당 5회) */
const SEND_INTERVAL_MS = 200
/** 연결 유지 ping 간격 (API 설계서 4장 30초) */
const PING_INTERVAL_MS = 30_000
/** camera_id 쿼리가 없을 때 보낼 카메라 (mock C-01과 같음) */
const ALL_CAMERAS = ['cam1', 'cam2']

/** mock이 보내는 이벤트 이름과 data(문자열 그대로) */
type LiveEvents = {
  message: string
  detections: string
  ping: string
}

// S-02 GET /stream/detections mock (API 설계서 4.1)
// 연결 직후 카메라별 값을 한 번 보내고, 그 뒤 200ms마다 카메라별 최신 값을 보낸다. id·Last-Event-ID 재전송은 없다
// camera_id를 반복 쿼리로 고르고, 없으면 mock 카메라 전체를 보낸다
export const liveDetectionHandlers = [
  sse<LiveEvents>(`${BASE}/stream/detections`, ({ client, request }) => {
    const requested = new URL(request.url).searchParams.getAll('camera_id')
    const cameraIds = requested.length > 0 ? requested : ALL_CAMERAS
    const startedAt = Date.now()
    let tick = 0

    const sendAll = () => {
      for (const cameraId of cameraIds) {
        client.send({
          event: 'detections',
          data: JSON.stringify(mockLiveDetections(cameraId, Date.now() - startedAt, tick)),
        })
      }
      tick += 1
    }

    sendAll()
    const sendTimer = setInterval(sendAll, SEND_INTERVAL_MS)
    const pingTimer = setInterval(() => client.send({ event: 'ping', data: '{}' }), PING_INTERVAL_MS)
    // 연결이 닫히면(EventSource.close, StrictMode 이중 연결 등) 전송을 멈춘다 (onSseClose.ts)
    onSseClose(client, request, () => {
      clearInterval(sendTimer)
      clearInterval(pingTimer)
    })
  }),
]
