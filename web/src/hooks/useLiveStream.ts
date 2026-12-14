import { useCallback, useEffect, useSyncExternalStore } from 'react'
import {
  closeLiveStreamNow,
  CONNECTING_SNAPSHOT,
  getLiveStreamSnapshot,
  retryLiveStream,
  subscribeLiveStream,
  type LiveStreamSnapshot,
} from '../lib/liveStreams.ts'

const noopUnsubscribe = () => {}

/**
 * 카메라 실시간 영상(WHEP) 연결 상태. 같은 주소는 연결 하나를 같이 쓴다 (lib/liveStreams.ts)
 * enabled가 false거나 webrtcUrl이 null이면 연결하지 않는다. enabled가 false로 바뀌면(offline) 연결을 바로 닫는다
 */
export function useLiveStream(
  webrtcUrl: string | null,
  enabled: boolean,
): LiveStreamSnapshot & { retry: () => void } {
  const key = enabled ? webrtcUrl : null

  const subscribe = useCallback(
    (listener: () => void) => (key == null ? noopUnsubscribe : subscribeLiveStream(key, listener)),
    [key],
  )
  const getSnapshot = useCallback(
    () => (key == null ? CONNECTING_SNAPSHOT : getLiveStreamSnapshot(key)),
    [key],
  )
  const snapshot = useSyncExternalStore(subscribe, getSnapshot)

  // 보기를 끝낸 연결은 보통 잠시 뒤에 닫지만(화면 전환 때 이어 쓰기), 연결 끊김이면 기다리지 않는다
  useEffect(() => {
    if (!enabled && webrtcUrl != null) closeLiveStreamNow(webrtcUrl)
  }, [enabled, webrtcUrl])

  const retry = useCallback(() => {
    if (key != null) retryLiveStream(key)
  }, [key])

  return { ...snapshot, retry }
}
