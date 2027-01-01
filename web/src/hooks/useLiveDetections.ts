import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useSyncExternalStore } from 'react'
import {
  clearAllLiveDetections,
  EMPTY_BOXES,
  getCameraBoxes,
  receiveLiveDetections,
  subscribeCameraBoxes,
  type LiveBox,
} from '../lib/liveDetections.ts'
import { recheckSession } from '../lib/sessionCheck.ts'
import type { LiveDetectionsEventData } from '../types/stream.ts'

const STREAM_URL = `${import.meta.env.VITE_API_BASE_URL ?? '/api/v1'}/stream/detections`

/**
 * 첫 응답이 SSE가 아니어서(예: 백엔드가 꺼져 proxy 502) 브라우저가 다시 붙지 않을 때 새로 연결할 때까지의 시간
 * S-01(useEventStream)과 같은 값. TODO(임시 규칙, #146): 값은 문서에 없다
 */
const RECONNECT_DELAY_MS = 5_000

const noopUnsubscribe = () => {}

/**
 * S-02 GET /stream/detections 연결 (API 설계서 4.1, 화면설계서 3.3). 대시보드당 하나만 연다(DashboardPage)
 * camera_id를 반복 쿼리로 보낸다. 받은 값은 lib/liveDetections.ts 저장소에 넣고, 오버레이가 카메라별로 읽는다
 * - Last-Event-ID 재전송이 없으므로, 끊기면(error) 박스를 바로 모두 숨기고 다시 연결되면 최신 값부터 그린다
 * - ping과 그 밖의 이벤트 이름은 듣지 않는다
 * - 페이지를 떠나거나 카메라 목록이 바뀌면 연결을 닫고 박스를 지운다
 * - 완전히 끊기면(CLOSED) 세션이 끝난 것인지 확인한다. 끝났으면 화면이 내려가며 이 연결도 닫힌다 (lib/sessionCheck.ts)
 */
export function useLiveDetectionsStream(cameraIds: readonly string[]): void {
  const queryClient = useQueryClient()
  // 순서만 바뀐 목록으로 다시 연결하지 않도록 정렬한 문자열을 키로 쓴다
  const key = [...new Set(cameraIds)].sort().join('\n')

  useEffect(() => {
    if (key === '') return
    const query = new URLSearchParams()
    for (const id of key.split('\n')) query.append('camera_id', id)
    const url = `${STREAM_URL}?${query}`

    let source: EventSource | null = null
    let retryTimer: ReturnType<typeof setTimeout> | undefined
    let disposed = false

    const connect = () => {
      const es = new EventSource(url)
      source = es

      es.addEventListener('detections', (e) => {
        try {
          receiveLiveDetections(JSON.parse((e as MessageEvent<string>).data) as LiveDetectionsEventData)
        } catch {
          // 깨진 메시지는 그것만 버린다 (초당 여러 번 오므로 로그를 남기지 않는다)
        }
      })

      es.addEventListener('error', () => {
        clearAllLiveDetections()
        // CONNECTING이면 브라우저가 다시 붙는다. CLOSED면 브라우저가 포기한 것이라 새로 연결한다
        if (es.readyState === EventSource.CLOSED) {
          es.close()
          recheckSession(queryClient)
          retryTimer = setTimeout(() => {
            if (!disposed) connect()
          }, RECONNECT_DELAY_MS)
        }
      })
    }

    connect()
    return () => {
      disposed = true
      clearTimeout(retryTimer)
      source?.close()
      clearAllLiveDetections()
    }
  }, [key, queryClient])
}

/** 이 카메라의 실시간 박스. cameraId가 null이면 빈 목록 */
export function useCameraBoxes(cameraId: string | null): readonly LiveBox[] {
  const subscribe = useCallback(
    (listener: () => void) => (cameraId == null ? noopUnsubscribe : subscribeCameraBoxes(cameraId, listener)),
    [cameraId],
  )
  const getSnapshot = useCallback(
    () => (cameraId == null ? EMPTY_BOXES : getCameraBoxes(cameraId)),
    [cameraId],
  )
  return useSyncExternalStore(subscribe, getSnapshot)
}
