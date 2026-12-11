// 필터에 쓰는 카메라 목록
// TODO(C-01): GET /cameras 연동 후 응답(camera_id, name)으로 교체. 지금은 개발용 mock과 같은 값의 임시 목록
// (앱 코드에서 mocks를 불러오면 운영 빌드에 mock 데이터가 들어가므로 따로 둔다)
export interface CameraOption {
  camera_id: string
  name: string
}

export const TEMP_CAMERAS: CameraOption[] = [
  { camera_id: 'cam1', name: '가상 카메라 1' },
  { camera_id: 'cam2', name: '가상 카메라 2' },
]
