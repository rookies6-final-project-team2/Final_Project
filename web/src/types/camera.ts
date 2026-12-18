// C-01 카메라 목록 타입 (API 설계서 2.4 CameraStatus, 5장 카메라 API)
// 서버가 문서에 없는 status 값을 보내도 화면이 깨지지 않도록 표시 매핑에서 기본값을 둔다 (lib/cameraDisplay.ts)

/** online 수신 중, reconnecting 연결 복구 중, offline 엔진 종료 */
export type CameraStatus = 'online' | 'reconnecting' | 'offline'

export interface Camera {
  camera_id: string
  name: string
  /** 장소 또는 장면 표시명 */
  site: string
  is_ir: boolean
  /** stream_path로 구성한 WHEP 주소. 백엔드가 주소를 만들 수 없으면(기준 주소 미설정) null */
  webrtc_url: string | null
  /** 가장 최근 엔진 상태. 첫 상태가 오기 전에는 null */
  status: CameraStatus | null
  /** 마지막 프레임 시각 (UTC epoch 밀리초). 첫 상태가 오기 전에는 null */
  last_frame_ts: number | null
}

/** C-01 GET /cameras 응답. next_cursor는 항상 null */
export interface CameraListResponse {
  items: Camera[]
  next_cursor: string | null
}
