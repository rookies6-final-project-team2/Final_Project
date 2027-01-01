import { setupWorker } from 'msw/browser'
import { handlers } from './handlers.ts'
import { mockAuthControls } from './handlers/auth.ts'
import { mockEventControls } from './handlers/events.ts'
import { mockRoiControls } from './handlers/rois.ts'

export const worker = setupWorker(...handlers)

declare global {
  interface Window {
    /** mock 모드 화면 확인용 세션 만료·로그인 API 오류 (handlers/auth.ts) */
    __mockAuth?: typeof mockAuthControls
    /** mock 모드 화면 확인용 ROI 저장소 조작 (handlers/rois.ts) */
    __mockRoi?: typeof mockRoiControls
    /** mock 모드 화면 확인용 이벤트 대량 추가 (handlers/events.ts) */
    __mockEvents?: typeof mockEventControls
  }
}

window.__mockAuth = mockAuthControls
window.__mockRoi = mockRoiControls
window.__mockEvents = mockEventControls
