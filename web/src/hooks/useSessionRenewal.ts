import { useEffect, useEffectEvent } from 'react'
import { renewSession } from '../api/auth.ts'

/**
 * 세션을 연장하는 간격. 백엔드의 유휴 만료 시간보다 충분히 짧아야 한다(3분의 1 이하 권장)
 * TODO(백엔드 확인, #266): 만료 정책 수치가 미정이라(화면설계서 3.6) 임시로 5분을 쓴다
 */
const RENEW_INTERVAL_MS = 5 * 60_000

const INPUT_EVENTS = ['pointerdown', 'pointermove', 'keydown', 'wheel'] as const

/**
 * 관제 웹을 쓰는 동안 세션을 연장한다 (A-04, 화면설계서 3.6)
 * - watching이 true(대시보드): 화면이 보이는 동안은 입력이 없어도 사용 중으로 본다
 * - 그 밖의 화면: 최근 한 간격 안에 마우스·키보드 입력이 있었을 때만
 * - 처음 열 때 한 번 연장한다. 새로고침하거나 탭을 다시 열었을 때 남은 시간이 짧을 수 있다
 * - 오래 비웠다가 돌아오면 다음 주기를 기다리지 않고 바로 연장한다
 * 401은 api/client.ts가 만료로 알린다. 그 밖의 실패는 다음 주기에 다시 시도한다
 * TODO(팀 확인, #266): 대시보드가 아닌 화면의 기준은 문서에 없다
 */
export function useSessionRenewal(watching: boolean): void {
  const isWatching = useEffectEvent(() => watching && document.visibilityState === 'visible')

  useEffect(() => {
    let lastRenewAt = 0
    let lastInputAt = 0

    const renew = () => {
      lastRenewAt = Date.now()
      renewSession().catch(() => {})
    }
    const renewIfDue = () => {
      if (Date.now() - lastRenewAt >= RENEW_INTERVAL_MS) renew()
    }

    const onInput = () => {
      lastInputAt = Date.now()
      renewIfDue()
    }
    const onVisibilityChange = () => {
      if (isWatching()) renewIfDue()
    }

    renew()
    const timer = setInterval(() => {
      if (isWatching() || Date.now() - lastInputAt <= RENEW_INTERVAL_MS) renew()
    }, RENEW_INTERVAL_MS)
    INPUT_EVENTS.forEach((type) => window.addEventListener(type, onInput, { capture: true, passive: true }))
    document.addEventListener('visibilitychange', onVisibilityChange)

    return () => {
      clearInterval(timer)
      INPUT_EVENTS.forEach((type) => window.removeEventListener(type, onInput, { capture: true }))
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }, [])
}
