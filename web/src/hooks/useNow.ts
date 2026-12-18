import { useEffect, useState } from 'react'

/**
 * 지금 시각(epoch ms). enabled일 때만 intervalMs마다 갱신한다
 * 진행 중 이벤트의 체류 시간처럼 시간이 흐르는 표시에 쓴다
 */
export function useNow(enabled: boolean, intervalMs = 1000): number {
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    if (!enabled) return
    const id = window.setInterval(() => setNow(Date.now()), intervalMs)
    return () => window.clearInterval(id)
  }, [enabled, intervalMs])

  return now
}
