import { useQuery } from '@tanstack/react-query'
import { fetchCameras } from '../api/cameras.ts'

/** C-01 카메라 목록. camera.status SSE를 받으면 이 캐시(['cameras'])를 고친다 */
export function useCameras() {
  return useQuery({
    queryKey: ['cameras'],
    queryFn: ({ signal }) => fetchCameras(signal),
  })
}
