import type { Camera } from '../../types/camera.ts'

// 출처: API 설계서 5장 C-02 단건 응답 예시의 필드 구성
// 이름은 이벤트 mock(fixtures/events.ts)의 camera_name과 맞춘다
// webrtc_url은 로컬 compose의 MediaMTX(WebRTC 8889) 경로. 실제 값은 백엔드가 stream_path로 만든다
// 화면 상태를 골고루 보이려고 cam1은 수신 중, cam2는 재연결 중으로 둔다
const loadedAt = Date.now()

export const mockCameras: Camera[] = [
  {
    camera_id: 'cam1',
    name: '가상 카메라 1',
    site: '공개 데이터셋',
    is_ir: false,
    webrtc_url: 'http://localhost:8889/cam1/whep',
    status: 'online',
    last_frame_ts: loadedAt,
  },
  {
    camera_id: 'cam2',
    name: '가상 카메라 2',
    site: '실습실',
    is_ir: true,
    webrtc_url: 'http://localhost:8889/cam2/whep',
    status: 'reconnecting',
    last_frame_ts: loadedAt - 42_000,
  },
]
