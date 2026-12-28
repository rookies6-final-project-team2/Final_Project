import { http, HttpResponse, type RequestHandler } from 'msw'
import type { ApiErrorBody } from '../types/api.ts'
import { authHandlers } from './handlers/auth.ts'
import { cameraHandlers } from './handlers/cameras.ts'
import { dispatchHandlers } from './handlers/dispatches.ts'
import { eventHandlers } from './handlers/events.ts'
import { labelHandlers } from './handlers/labels.ts'
import { liveDetectionHandlers } from './handlers/liveDetections.ts'
import { roiHandlers } from './handlers/rois.ts'
import { streamHandlers } from './handlers/stream.ts'

const BASE = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

// API mock handler 목록. 형식은 API 설계서를 그대로 따른다
export const handlers: RequestHandler[] = [
  // 로그인 확인이 켜져 있으면 세션 없는 요청을 401로 끝내므로 반드시 맨 앞에 둔다
  ...authHandlers,
  ...cameraHandlers,
  ...roiHandlers,
  ...eventHandlers,
  ...dispatchHandlers,
  ...labelHandlers,
  ...streamHandlers,
  ...liveDetectionHandlers,
  // mock 전용: 아직 mock이 없는 API는 백엔드로 넘기지 않고 501로 끝낸다 (반드시 목록 맨 끝)
  // 오류 본문은 API 설계서 2.3 형식. MOCK_NOT_IMPLEMENTED는 실제 API 오류 코드가 아니다
  http.all(`${BASE}/*`, ({ request }) =>
    HttpResponse.json<ApiErrorBody>(
      {
        error: {
          code: 'MOCK_NOT_IMPLEMENTED',
          message: `mock에 없는 API입니다: ${request.method} ${new URL(request.url).pathname}`,
        },
      },
      { status: 501 },
    ),
  ),
]
