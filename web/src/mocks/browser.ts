import { setupWorker } from 'msw/browser'
import { handlers } from './handlers.ts'
import { mockEventControls } from './handlers/events.ts'
import { mockRoiControls } from './handlers/rois.ts'

export const worker = setupWorker(...handlers)

declare global {
  interface Window {
    /** mock 모드 화면 확인용 ROI 저장소 조작 (handlers/rois.ts) */
    __mockRoi?: typeof mockRoiControls
    /** mock 모드 화면 확인용 이벤트 대량 추가 (handlers/events.ts) */
    __mockEvents?: typeof mockEventControls
  }
}

window.__mockRoi = mockRoiControls
window.__mockEvents = mockEventControls
