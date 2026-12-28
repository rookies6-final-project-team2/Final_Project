/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string
  /** 'false'가 아니면 개발 모드에서 MSW mock을 켠다 (기본 true) */
  readonly VITE_ENABLE_MOCK?: string
  /** 'true'일 때만 로그인 확인을 켠다 (기본 꺼짐) */
  readonly VITE_ENABLE_AUTH?: string
  /** 실시간 검출 박스(S-02)를 받은 뒤 화면에 반영하기까지 늦출 시간(ms). 기본 0 */
  readonly VITE_LIVE_BBOX_DELAY_MS?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
