import { useQuery } from '@tanstack/react-query'
import { ApiError } from '../api/client.ts'
import { fetchRoiConfig } from '../api/rois.ts'

/**
 * R-01 카메라별 ROI 설정. cameraId가 null이면 조회하지 않는다
 * W-01·W-03은 ROI명(rois[].name)과 감시 구역 점선(rois[].polygon)에, W-05는 ROI명에만 쓴다. 실패하면 ROI 없이 화면을 그린다
 * W-04는 편집할 설정으로 쓰고, 실패하면 안내와 [다시 시도]를 보인다
 * 4xx(404 CAMERA_NOT_FOUND 등)는 다시 시도해도 같으므로 바로 오류로 둔다
 */
export function useRoiConfig(cameraId: string | null) {
  return useQuery({
    queryKey: ['rois', cameraId],
    queryFn: ({ signal }) => fetchRoiConfig(cameraId as string, signal),
    enabled: cameraId != null,
    retry: (failureCount, error) =>
      !(error instanceof ApiError && error.status < 500) && failureCount < 2,
  })
}
