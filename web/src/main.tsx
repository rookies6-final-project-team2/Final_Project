import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import 'pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css'
import './index.css'
import { focusManager } from '@tanstack/react-query'
import App from './App.tsx'

/**
 * 이 시간보다 오래 숨겨졌다가 돌아오면 MSW를 다시 연결한다 (mock 모드만).
 * 짧게 탭을 바꿀 때마다 재연결 로그·오류가 찍히지 않게 하려는 값이다.
 * Service Worker가 쉬다가 종료되는 시간은 브라우저가 정하며, 25초는 그보다 조금 짧게 잡은 경험값이다
 */
const MSW_RECONNECT_AFTER_MS = 25_000

// 개발 모드이고 VITE_ENABLE_MOCK이 'false'가 아닐 때만 MSW mock을 켠다(기본 켬)
// 실제 백엔드 연동 시험은 VITE_ENABLE_MOCK=false. 운영 빌드에는 mocks 코드가 들어가지 않는다
async function enableMocking() {
  if (!import.meta.env.DEV || import.meta.env.VITE_ENABLE_MOCK === 'false') {
    return
  }
  const { worker } = await import('./mocks/browser.ts')

  // 처음 시작과 재연결에 같은 옵션을 쓴다. quiet를 켜면 [MSW] 요청 로그가 꺼진다
  const workerStartOptions = {
    // MSW가 처리하지 못한 /api 요청은 콘솔에 경고한다. 정적 파일 등은 그냥 넘긴다
    onUnhandledRequest(request: Request, print: { warning: () => void }) {
      const url = new URL(request.url)
      if (url.origin === location.origin && url.pathname.startsWith('/api')) {
        print.warning()
      }
    },
  }

  await worker.start(workerStartOptions)

  // Service Worker는 탭이 뒤에 있는 동안 종료됐다가 다시 켜질 수 있고, 그때 MSW가 이 탭을 잊는다
  // (모든 요청이 MSW를 거치지 않고 네트워크로 감). 화면이 다시 보이면 stop → start로 이 탭을 다시 등록한다
  // - 재연결할 때마다 "Mocking disabled." / "Mocking enabled." 로그가 찍힌다
  // - start는 내부에서 registration.update()를 catch 없이 부른다. 갱신이 실패하면
  //   "Failed to update a ServiceWorker ... Not found"가 Uncaught로 찍히지만 재연결은 그대로 끝난다
  let reconnecting: Promise<void> | null = null
  const reconnect = () => {
    reconnecting ??= (async () => {
      try {
        worker.stop()
        await worker.start(workerStartOptions)
      } finally {
        reconnecting = null
      }
    })()
    return reconnecting
  }

  // TanStack Query의 창 포커스 재조회를 재연결이 끝난 뒤로 미룬다.
  // 기본 리스너를 그대로 두면 stop~start 사이에 재조회 요청이 MSW를 거치지 않고 나가 404가 난다
  let hiddenAt: number | null = null
  focusManager.setEventListener((handleFocus) => {
    const onVisibilityChange = async () => {
      if (document.visibilityState !== 'visible') {
        hiddenAt ??= Date.now()
        handleFocus(false)
        return
      }
      const hiddenFor = hiddenAt == null ? 0 : Date.now() - hiddenAt
      hiddenAt = null
      try {
        if (hiddenFor >= MSW_RECONNECT_AFTER_MS) await reconnect()
      } finally {
        handleFocus(true)
      }
    }
    document.addEventListener('visibilitychange', onVisibilityChange)
    return () => document.removeEventListener('visibilitychange', onVisibilityChange)
  })
}

enableMocking().then(() => {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
})
