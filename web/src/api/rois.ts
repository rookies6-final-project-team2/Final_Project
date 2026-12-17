import type { RoiConfig, RoiSaveRequest } from '../types/roi.ts'
import { apiGet, apiPut } from './client.ts'

/** R-01 GET /cameras/{camera_id}/rois (API 설계서 6장). 없는 카메라는 404 CAMERA_NOT_FOUND */
export function fetchRoiConfig(cameraId: string, signal?: AbortSignal) {
  return apiGet<RoiConfig>(`/cameras/${encodeURIComponent(cameraId)}/rois`, {}, signal)
}

/**
 * R-02 PUT /cameras/{camera_id}/rois (API 설계서 6장). 전체 교체
 * 성공 200은 R-01과 같은 구조. 편집 기준 버전이 다르면 409 CONFIG_CONFLICT, 배회 dwell_ms가 범위 밖이면 400 INVALID_PARAMETER
 */
export function saveRoiConfig(cameraId: string, body: RoiSaveRequest) {
  return apiPut<RoiConfig>(`/cameras/${encodeURIComponent(cameraId)}/rois`, body)
}
