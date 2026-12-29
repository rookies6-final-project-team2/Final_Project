import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useEffectEvent, useState } from 'react'
import { recheckSession } from '../lib/sessionCheck.ts'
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
 * - 끊겼다가 다시 열리면 updated_since로 한 번 다시 맞춘다 (lib/streamResync.ts)
 * - 끊긴 동안과 다시 맞추는 동안 받은 알림(Last-Event-ID 재전송 포함)으로는 재조회하지 않고 모아 두었다가,
 *   다 맞춘 뒤 한 번만 반영한다. 토스트는 그대로 띄운다
 * - 재조회가 실패해도 TanStack Query가 이전 데이터를 남기므로 화면은 이전 값을 유지한다
 * - 완전히 끊기면(CLOSED) 세션이 끝난 것인지 확인한다. 끝났으면 화면이 내려가며 이 연결도 닫힌다 (lib/sessionCheck.ts)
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
    /** open 평소, lost 끊김, resyncing 재연결 후 다시 맞추는 중. lost·resyncing에는 알림으로 재조회하지 않는다 */
    let phase: 'open' | 'lost' | 'resyncing' = 'open'
    /** lost·resyncing 중 알림을 받은 이벤트. 다시 맞춘 뒤 한 번에 반영한다 */
    const heldEventIds = new Set<string>()
    /** lost·resyncing 중 이벤트 알림을 받았는지 (목록을 한 번 더 불러올지) */
    let heldEvents = false
    /** lost·resyncing 중 C-01 캐시에 없는 카메라 상태를 받았는지 */
    let heldCameras = false

    /** 알림을 받은 이벤트를 반영한다. 끊김·재동기화 중이면 모아 두고 끝난 뒤 한 번만 반영한다 */
    const refreshEvent = (eventId: string, includeDetail: boolean) => {
      if (phase !== 'open') {
        heldEvents = true
        if (includeDetail) heldEventIds.add(eventId)
        return
      }
      void queryClient.invalidateQueries({ queryKey: ['events'] })
      if (includeDetail) void queryClient.invalidateQueries({ queryKey: ['event', eventId] })
    }

    /** 모아 둔 알림을 반영한다. 재동기화가 목록·C-01을 이미 다시 불러왔으므로 그 뒤에 받은 것만 한 번 더 */
    const flushHeld = () => {
      const ids = [...heldEventIds]
      const events = heldEvents
      const cameras = heldCameras
      heldEventIds.clear()
      heldEvents = false
      heldCameras = false
      for (const id of ids) void queryClient.invalidateQueries({ queryKey: ['event', id] })
      if (events) void queryClient.invalidateQueries({ queryKey: ['events'] })
      if (cameras) void queryClient.invalidateQueries({ queryKey: ['cameras'] })
    }

    /**
     * 다시 열린 뒤 updated_since로 한 번 맞춘다 (lib/streamResync.ts). 동시에 두 번 돌지 않는다
     * 맞추는 중에 또 끊겼다가 이미 다시 열렸으면 그 끊긴 시각으로 한 번 더, 아직 끊겨 있으면 다음 open에 맡긴다
     */
    const isOpen = () => source?.readyState === EventSource.OPEN
    const resync = async () => {
      phase = 'resyncing'
      while (lostAt != null && !disposed && isOpen()) {
        const since = lostAt
        lostAt = null
        await resyncAfterReconnect(queryClient, since)
      }
      if (disposed) return
      if (!isOpen()) {
        // 맞추는 중에 다시 끊겼다. lostAt이 남아 있으므로 다음 open에서 다시 맞춘다
        phase = 'lost'
        return
      }
      phase = 'open'
      flushHeld()
    }

    const connect = () => {
      const es = new EventSource(STREAM_URL)
      source = es

      es.addEventListener('open', () => {
        setState('open')
        if (lostAt != null && phase !== 'resyncing') void resync()
      })

      es.addEventListener('error', () => {
        lostAt ??= Date.now()
        if (phase === 'open') phase = 'lost'
        setState('lost')
        // CONNECTING이면 브라우저가 다시 붙는다. CLOSED면 브라우저가 포기한 것이라 새로 연결한다
        if (es.readyState === EventSource.CLOSED) {
          es.close()
          recheckSession(queryClient)
          retryTimer = setTimeout(() => {
            if (!disposed) connect()
          }, RECONNECT_DELAY_MS)
        }
      })

      es.addEventListener('event.created', (e) => {
        const data = parseData<EventCreatedEventData>(e)
        if (data == null) return
        refreshEvent(data.event_id, false)
        handleCreated(data)
      })

      es.addEventListener('event.updated', (e) => {
        const data = parseData<EventUpdatedEventData>(e)
        if (data != null) refreshEvent(data.event_id, true)
      })

      es.addEventListener('event.reviewed', (e) => {
        const data = parseData<EventReviewedEventData>(e)
        if (data != null) refreshEvent(data.event_id, true)
      })

      es.addEventListener('camera.status', (e) => {
        const data = parseData<CameraStatusEventData>(e)
        if (data == null) return
        const cached = queryClient.getQueryData<CameraListResponse>(['cameras'])
        if (cached == null || !cached.items.some((c) => c.camera_id === data.camera_id)) {
          // 아직 C-01을 받지 않았거나 모르는 카메라면 C-01을 다시 조회한다 (끊김·재동기화 중이면 끝난 뒤에)
          if (phase === 'open') void queryClient.invalidateQueries({ queryKey: ['cameras'] })
          else heldCameras = true
          return
        }
        // 캐시만 고치므로(재조회 아님) 끊김·재동기화 중에도 바로 반영한다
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
