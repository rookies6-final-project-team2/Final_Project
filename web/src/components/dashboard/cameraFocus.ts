/** 카메라 타일의 "크게 보기" 버튼 id. 크게 보기를 닫고 돌아올 때 키보드 초점을 되돌린다 */
export function cameraOpenButtonId(cameraId: string): string {
  return `camera-open-${cameraId}`
}
