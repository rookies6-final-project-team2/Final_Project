import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useEffectEvent, useState } from 'react'
import { resyncAfterReconnect } from '../lib/streamResync.ts'
import type { CameraListResponse } from '../types/camera.ts'
import type {
  CameraStatusEventData,
  EventCreatedEventData,
  EventReviewedEventData,
  EventUpdatedEventData,
} from '../types/stream.ts'

const STREAM_URL = `${import.meta.env.VITE_API_BASE_URL ?? '/api/v1'}/stream`

/**
 * 첫 응답이 SSE가 아니어서(예: 백엔드가 꺼져 proxy 502) 브라우저가 다시 붙지 않을 때 새로 연결할 때까지의 시간
 * TODO(임시 규칙, #85): 값은 문서에 없다. 새 연결은 Last-Event-ID가 없으므로 재연결 재조회로 맞춘다
 */
const RECONNECT_DELAY_MS = 5_000

/** connecting 처음 연결 중, open 수신 중, lost 끊김(재연결 중) */
export type StreamState = 'connecting' | 'open' | 'lost'

interface UseEventStreamOptions {
  /** event.created를 받았을 때 (토스트) */
  onCreated?: (data: EventCreatedEventData) => void
}

/** data JSON을 읽는다. 깨졌으면 그 메시지만 버린다 */
function parseData<T>(event: Event): T | null {
  try {
    return JSON.parse((event as MessageEvent<string>).data) as T
  } catch {
    console.warn(`[SSE] ${event.type} data를 읽지 못해 버립니다.`, (event as MessageEvent).data)
    return null
  }
}

/**
 * S-01 GET /stream 연결 (API 설계서 4장, 화면설계서 3.3). 앱 전체에서 하나만 연다(AppLayout)
 * 재연결과 Last-Event-ID는 브라우저 EventSource 기본 동작에 맡긴다
 * - event.created: 목록(['events']) 무효화 → 처리할 이벤트·W-02 목록·건수·타일 개수 갱신, onCreated 호출
 * - event.updated / event.reviewed: 목록과 그 이벤트의 E-02(['event', id]) 무효화
 *   (선택한 이벤트가 목록에서 빠지면 useDashboardSelection이 다음 → 이전 → 해제로 넘긴다)
 * - camera.status: C-01 캐시(['cameras'])에서 그 카메라의 status·last_frame_ts만 바꾼다
 * - ping과 그 밖의 이벤트 이름은 듣지 않는다
 * - 끊겼다가 다시 열리면 updated_since로 다시 맞춘다 (lib/streamResync.ts)
 * TODO(미결): 세션 만료·로그아웃 때 연결 끊기(API 설계서 9장)는 A-01~04 연동 때
 */
export function useEventStream({ onCreated }: UseEventStreamOptions = {}): StreamState {
  const queryClient = useQueryClient()
  const [state, setState] = useState<StreamState>('connecting')
  const handleCreated = useEffectEvent((data: EventCreatedEventData) => onCreated?.(data))

  useEffect(() => {
    let source: EventSource | null = null
    let retryTimer: ReturnType<typeof setTimeout> | undefined
    let disposed = false
    /** 처음 끊긴 시각(브라우저 시각). 다시 열리면 이 시각 기준으로 재조회한다 */
    let lostAt: number | null = null

    const invalidateEvent = (eventId: string) =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ['events'] }),
        queryClient.invalidateQueries({ queryKey: ['event', eventId] }),
      ])

    const connect = () => {
      const es = new EventSource(STREAM_URL)
      source = es

      es.addEventListener('open', () => {
        setState('open')
        if (lostAt != null) {
          const since = lostAt
          lostAt = null
          void resyncAfterReconnect(queryClient, since)
        }
      })

      es.addEventListener('error', () => {
        lostAt ??= Date.now()
        setState('lost')
        // CONNECTING이면 브라우저가 다시 붙는다. CLOSED면 브라우저가 포기한 것이라 새로 연결한다
        if (es.readyState === EventSource.CLOSED) {
          es.close()
          retryTimer = setTimeout(() => {
            if (!disposed) connect()
          }, RECONNECT_DELAY_MS)
        }
      })

      es.addEventListener('event.created', (e) => {
        const data = parseData<EventCreatedEventData>(e)
        if (data == null) return
        void queryClient.invalidateQueries({ queryKey: ['events'] })
        handleCreated(data)
      })

      es.addEventListener('event.updated', (e) => {
        const data = parseData<EventUpdatedEventData>(e)
        if (data != null) void invalidateEvent(data.event_id)
      })

      es.addEventListener('event.reviewed', (e) => {
        const data = parseData<EventReviewedEventData>(e)
        if (data != null) void invalidateEvent(data.event_id)
      })

      es.addEventListener('camera.status', (e) => {
        const data = parseData<CameraStatusEventData>(e)
        if (data == null) return
        const cached = queryClient.getQueryData<CameraListResponse>(['cameras'])
        if (cached == null || !cached.items.some((c) => c.camera_id === data.camera_id)) {
          // 아직 C-01을 받지 않았거나 모르는 카메라면 C-01을 다시 조회한다
          void queryClient.invalidateQueries({ queryKey: ['cameras'] })
          return
        }
        queryClient.setQueryData<CameraListResponse>(['cameras'], {
          ...cached,
          items: cached.items.map((c) =>
            c.camera_id === data.camera_id
              ? { ...c, status: data.status, last_frame_ts: data.last_frame_ts }
              : c,
          ),
        })
      })
    }

    connect()
    return () => {
      disposed = true
      clearTimeout(retryTimer)
      source?.close()
    }
  }, [queryClient])

  return state
}
