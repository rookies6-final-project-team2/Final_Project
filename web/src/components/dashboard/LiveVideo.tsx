import type { CSSProperties } from 'react'
import { formatKstTime } from '../../lib/time.ts'
import type { Camera } from '../../types/camera.ts'
import CameraNameChip from './CameraNameChip.tsx'

/** 16:9 영상이 영역의 폭과 높이를 모두 넘지 않는 폭 (cqw·cqh는 감싼 상자 기준) */
const videoStyle = { width: 'min(100cqw, calc(100cqh * 16 / 9))' } as CSSProperties

interface LiveVideoProps {
  /** 확대해서 보는 카메라. C-01에 없으면 null */
  camera: Camera | null
  /** camera가 없을 때 쓸 이름 */
  fallbackName: string
  fallbackCameraId: string
}

const overlayClass = 'rounded-full border border-line2 bg-night/75 backdrop-blur-sm'

// 이벤트 선택 상태의 큰 실시간 영상 (화면설계서 W-01 #13·#14). 영역 안에서 16:9를 지키며 가장 크게 그린다
// 영상 위에 LIVE·이름 칩(위), 마지막 프레임(아래)을 겹쳐 올린다
// TODO(팀 확인, #85): 영상 탭(실시간 / 근거 스냅샷 / 구간 재생)은 #85 범위 밖이라 넣지 않고 LIVE 표시만 둔다
// bbox·ROI 점선도 #85 범위 밖
function LiveVideo({ camera, fallbackName, fallbackCameraId }: LiveVideoProps) {
  return (
    // 위쪽 정렬: 영상 윗변을 오른쪽 열 "VLM 판정" 제목과 맞추고, 남는 세로 공간은 아래로 둔다
    <div className="flex size-full items-start justify-center [container-type:size]">
      <div
        style={videoStyle}
        className="relative aspect-video overflow-hidden rounded-lg border border-line2 bg-night"
      >
        {/* 영상 자리. TODO(#85): WHEP 실시간 영상(webrtc_url) 연결, object-fit: contain */}
        <div className="flex size-full items-center justify-center text-sm text-faint">
          영상 연결 전입니다.
        </div>

        <div className="absolute inset-x-2 top-2 flex items-center gap-2">
          <span className={`flex h-[26px] items-center gap-1.5 px-2.5 text-xs font-bold text-ivory ${overlayClass}`}>
            <span aria-hidden className="size-2 rounded-full bg-red" />
            LIVE
          </span>
          {camera ? (
            <CameraNameChip camera={camera} />
          ) : (
            <span className={`flex h-[26px] items-center px-2.5 text-xs font-bold text-ivory ${overlayClass}`}>
              {fallbackName} <span className="ml-1.5 font-normal text-mute">{fallbackCameraId}</span>
            </span>
          )}
        </div>

        {camera && (
          <div className="absolute bottom-2 left-2">
            <span className={`flex h-[26px] items-center px-2.5 text-xs text-mute ${overlayClass}`}>
              마지막 프레임&nbsp;<span className="text-ivory">{formatKstTime(camera.last_frame_ts)}</span>
            </span>
          </div>
        )}
      </div>
    </div>
  )
}

export default LiveVideo
