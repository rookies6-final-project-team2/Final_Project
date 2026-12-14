import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // API_PROXY_TARGET은 VITE_ 접두어가 없어 브라우저 코드에 들어가지 않고 여기서만 읽는다
  const env = loadEnv(mode, process.cwd(), '')
  // 기본값은 127.0.0.1: Windows에서 localhost가 ::1로 풀리면 127.0.0.1에만 열린 백엔드에 붙지 못한다
  const apiProxyTarget = env.API_PROXY_TARGET || 'http://127.0.0.1:8000'
  // mock 모드(기본)에서는 proxy를 켜지 않는다. MSW가 놓친 /api 요청이 백엔드로 새지 않고 404로 끝난다
  const useProxy = env.VITE_ENABLE_MOCK === 'false'

  return {
    plugins: [react(), tailwindcss()],
    server: {
      // 개발 서버의 /api 요청을 백엔드로 넘긴다 (VITE_ENABLE_MOCK=false일 때만)
      proxy: useProxy
        ? { '/api': { target: apiProxyTarget, changeOrigin: true } }
        : undefined,
    },
  }
})
