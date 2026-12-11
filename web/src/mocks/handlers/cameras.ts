import { http, HttpResponse } from 'msw'
import type { CameraListResponse } from '../../types/camera.ts'
import { mockCameras } from '../fixtures/cameras.ts'

const BASE = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

// C-01 GET /cameras: items와 next_cursor=null (API 설계서 5장)
export const cameraHandlers = [
  http.get(`${BASE}/cameras`, () =>
    HttpResponse.json<CameraListResponse>({ items: mockCameras, next_cursor: null }),
  ),
]
