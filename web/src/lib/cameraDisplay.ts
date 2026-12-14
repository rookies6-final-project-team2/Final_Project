// 카메라 상태 → 화면 문구·색 (화면설계서 4.3 camera.status)
// 문서에 없는 값이 오면 원문을 회색으로 보여준다(fallback)
import type { StatusDisplay } from './eventDisplay.ts'

const CAMERA_STATUS: Record<string, StatusDisplay> = {
  online: { label: '수신 중', tone: 'green' },
  reconnecting: { label: '재연결 중', tone: 'amber' },
  offline: { label: '연결 끊김', tone: 'red' },
}

/** 연결 끊김(offline)인지. 이벤트 배지가 있어도 영상 자리에 따로 알린다 (CameraOfflineNotice) */
export function isCameraOffline(value: string | null | undefined): boolean {
  return value === 'offline'
}

/** 첫 상태를 받기 전(null)은 "상태 확인 중" */
export function cameraStatusDisplay(value: string | null | undefined): StatusDisplay {
  if (value == null) return { label: '상태 확인 중', tone: 'gray' }
  return CAMERA_STATUS[value] ?? { label: value, tone: 'gray' }
}
