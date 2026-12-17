// W-04 [저장](R-02) 실패 문구 (화면설계서 W-04 #9·#10, API 설계서 2.3·6장)
import { ApiError } from '../api/client.ts'
import { UNSUPPORTED_MESSAGE, isInvalidParameter, isUnsupportedApi } from './apiErrorMessage.ts'

/** 409 CONFIG_CONFLICT 안내 (화면설계서 7장 "ROI 저장 충돌") */
export const ROI_CONFLICT_MESSAGE = '다른 사용자가 먼저 저장했습니다. 최신 설정을 불러옵니다.'

/** 편집 기준 버전이 서버 버전과 달라 저장되지 않았는지 */
export function isRoiConflict(error: unknown): boolean {
  return error instanceof ApiError && error.status === 409 && error.code === 'CONFIG_CONFLICT'
}

/** 404 CAMERA_NOT_FOUND 안내 (R-01 조회·R-02 저장 공통) */
export const CAMERA_NOT_FOUND_MESSAGE = '등록되지 않은 카메라입니다.'

/** 등록되지 않은 카메라인지 (API 설계서 2.3 CAMERA_NOT_FOUND) */
export function isCameraNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404 && error.code === 'CAMERA_NOT_FOUND'
}

/**
 * 저장 실패 문구
 * - 409 CONFIG_CONFLICT: 화면설계서 문구. 화면은 최신 설정을 다시 불러온다
 * - 400 INVALID_PARAMETER: 배회 체류 시간은 화면에서 먼저 막으므로 그 밖의 입력 오류
 * - 404 CAMERA_NOT_FOUND: 저장 중에 카메라가 지워짐
 * - 404 NOT_FOUND·405: 백엔드에 아직 R-02가 없음
 * - 그 밖(네트워크·5xx): 편집 내용은 그대로 두고 다시 시도
 * TODO(임시 문구, #185): 409 말고는 저장 실패 문구가 화면설계서에 없다
 */
export function roiSaveErrorMessage(error: unknown): string {
  if (isRoiConflict(error)) return ROI_CONFLICT_MESSAGE
  if (isInvalidParameter(error)) return '입력값이 올바르지 않아 저장하지 못했습니다. 확인 후 다시 저장하십시오.'
  if (isCameraNotFound(error)) return CAMERA_NOT_FOUND_MESSAGE
  if (isUnsupportedApi(error)) return UNSUPPORTED_MESSAGE
  return '저장하지 못했습니다. 다시 시도하십시오.'
}
