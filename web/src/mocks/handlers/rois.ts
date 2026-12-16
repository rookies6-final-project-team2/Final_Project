import { http, HttpResponse } from 'msw'
import type { ApiErrorBody } from '../../types/api.ts'
import type { RoiConfig } from '../../types/roi.ts'
import { mockRoiConfigs } from '../fixtures/rois.ts'

const BASE = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

// R-01 GET /cameras/{camera_id}/rois (API 설계서 6장). 없는 카메라는 404 CAMERA_NOT_FOUND
// R-02 저장은 W-04 작업 때 만든다
export const roiHandlers = [
  http.get<{ cameraId: string }, never, RoiConfig | ApiErrorBody>(
    `${BASE}/cameras/:cameraId/rois`,
    ({ params }) => {
      const config = mockRoiConfigs[params.cameraId]
      if (config == null) {
        return HttpResponse.json<ApiErrorBody>(
          { error: { code: 'CAMERA_NOT_FOUND', message: '등록되지 않은 카메라입니다.' } },
          { status: 404 },
        )
      }
      return HttpResponse.json<RoiConfig>(config)
    },
  ),
]
