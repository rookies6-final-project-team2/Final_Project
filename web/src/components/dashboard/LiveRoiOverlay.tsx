import { useRoiConfig } from '../../hooks/useRoiConfig.ts'
import { isRoiFull } from '../../lib/roiDraft.ts'
import {
  ROI_DASH,
  ROI_HALO_CLASS,
  ROI_HALO_EXTRA,
  ROI_STROKE_CLASS,
  ROI_STROKE_NORMAL,
  roiFillClass,
} from '../../lib/roiStyle.ts'
import VideoContainArea from '../VideoContainArea.tsx'

interface LiveRoiOverlayProps {
  cameraId: string
  /** 영상 원본 크기 (videoWidth·videoHeight). ROI 다각형은 이 크기 전체 기준 0~1 */
  videoSize: { width: number; height: number }
}

// 실시간 영상 위 ROI 구역 (화면설계서 W-01 #4·#14 "ROI 다각형(점선)", #1 ROI 표시 토글)
// - R-01(useRoiConfig, W-03·W-04와 같은 캐시)을 읽어 그리는 읽기 전용 표시. 마우스 입력은 받지 않는다
// - 모양은 W-04의 고르지 않은 ROI와 같다(lib/roiStyle.ts: 강조색 점선 + 어두운 바깥선 + 옅은 채움). 이름표는 그리지 않는다
// - 사용 안 함(enabled=false) ROI와 화면 전체(roi-full, 테두리가 영상 가장자리와 겹침)는 그리지 않는다
// - R-01이 없거나 실패하면(실제 백엔드 404·405 등) 아무것도 그리지 않는다. 오류 안내도 하지 않는다
// - 좌표는 검출 박스와 같은 변환(VideoContainArea: object-contain 여백 맞춤 뒤 0~1). 검출 박스보다 먼저 그려 아래 층에 둔다
function LiveRoiOverlay({ cameraId, videoSize }: LiveRoiOverlayProps) {
  const { data } = useRoiConfig(cameraId)
  const rois = (data?.rois ?? []).filter((roi) => roi.enabled && !isRoiFull(roi) && roi.polygon.length >= 3)
  if (rois.length === 0) return null

  return (
    <VideoContainArea videoSize={videoSize}>
      <svg viewBox="0 0 1 1" preserveAspectRatio="none" className="absolute inset-0 size-full">
        {rois.map((roi) => {
          const points = roi.polygon.map(([x, y]) => `${x},${y}`).join(' ')
          return (
            <g key={roi.roi_id}>
              <polygon
                points={points}
                fill="none"
                strokeWidth={ROI_STROKE_NORMAL + ROI_HALO_EXTRA}
                strokeLinejoin="round"
                vectorEffect="non-scaling-stroke"
                className={ROI_HALO_CLASS}
              />
              <polygon
                points={points}
                strokeWidth={ROI_STROKE_NORMAL}
                strokeDasharray={ROI_DASH}
                strokeLinejoin="round"
                vectorEffect="non-scaling-stroke"
                className={`${roiFillClass(false, false)} ${ROI_STROKE_CLASS}`}
              />
            </g>
          )
        })}
      </svg>
    </VideoContainArea>
  )
}

export default LiveRoiOverlay
