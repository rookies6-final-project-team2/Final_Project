import { useMutation, useQueryClient } from '@tanstack/react-query'
import { saveRoiConfig } from '../api/rois.ts'
import { isRoiConflict } from '../lib/roiSaveError.ts'
import type { RoiSaveRequest } from '../types/roi.ts'

/**
 * R-02 ROI 설정 저장 (API 설계서 6장)
 * - 성공: 응답(R-01과 같은 구조)으로 ['rois', cameraId] 캐시를 바꾼다. W-03 ROI명·감시 구역도 새 값을 쓴다
 * - 409 CONFIG_CONFLICT: 최신 설정을 다시 불러온다(화면설계서 W-04 #10). 편집 상태 교체는 화면이 한다
 * 같은 요청을 다시 보내도 결과가 같지 않을 수 있어(버전 증가) 자동 재시도하지 않는다
 */
export function useSaveRoiConfig(cameraId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: RoiSaveRequest) => saveRoiConfig(cameraId, body),
    onSuccess: (config) => {
      queryClient.setQueryData(['rois', cameraId], config)
    },
    onError: (error) => {
      if (isRoiConflict(error)) return queryClient.invalidateQueries({ queryKey: ['rois', cameraId] })
    },
  })
}
