import type { Camera } from '../../types/camera.ts'

// 화면 확인용 추가 데이터 (원본 mock 아님): docs/interface에 C-01 응답 샘플이 없다
// 필드 구성은 API 설계서 5장 C-02 단건 응답 예시를 따른다
// 이름은 이벤트 mock(fixtures/events.ts)의 camera_name과 맞춘다
// webrtc_url은 로컬 compose의 MediaMTX(WebRTC 8889) 경로. 실제 값은 백엔드가 stream_path로 만든다
// mock 모드에서도 MediaMTX를 켜 두면 cam1은 실제로 재생된다. cam2는 시연 영상 구성(compose.demo.yaml)이거나 실물 카메라(CAM2_RTSP_SOURCE)가 연결됐을 때만 재생되고, 아니면 "영상을 불러오지 못했습니다."로 보인다
// 화면 상태를 골고루 보이려고 cam1은 수신 중(docs/interface/samples/status_online.json의 state와 같음), cam2는 재연결 중으로 둔다

/**
 * 화면 확인용: 마지막 프레임 시각을 페이지를 연 시각 기준으로 둔다
 * status_online.json의 last_frame_ts(1795445019987)는 고정 시각이라 "마지막 프레임"이 오래된 시각으로 보인다
 */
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
