import type { CameraListResponse } from '../types/camera.ts'
import { apiGet } from './client.ts'

/** C-01 GET /cameras (API 설계서 5장) */
export function fetchCameras(signal?: AbortSignal) {
  return apiGet<CameraListResponse>('/cameras', {}, signal)
}
