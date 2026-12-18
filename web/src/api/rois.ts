import type { RoiConfig } from '../types/roi.ts'
import { apiGet } from './client.ts'

/** R-01 GET /cameras/{camera_id}/rois (API 설계서 6장). 없는 카메라는 404 CAMERA_NOT_FOUND */
export function fetchRoiConfig(cameraId: string, signal?: AbortSignal) {
  return apiGet<RoiConfig>(`/cameras/${encodeURIComponent(cameraId)}/rois`, {}, signal)
}
