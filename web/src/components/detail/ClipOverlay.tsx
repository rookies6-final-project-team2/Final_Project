import type { Roi } from '../../types/roi.ts'
import type { Bbox } from '../../types/eventDetections.ts'
import VideoContainArea from '../VideoContainArea.tsx'

interface ClipOverlayProps {
  /** 영상 원본 크기. 0~1 좌표는 이 크기 전체 기준 */
  videoSize: { width: number; height: number }
  /** 이 이벤트의 ROI. 감시 구역 표시를 끄거나 R-01에서 찾지 못하면 null */
  roi: Roi | null
  /** 지금 재생 시각의 대상 bbox. 탐지 박스 표시를 끄거나 숨길 때(공백 등) null */
  bbox: Bbox | null
}

// 녹화 영상 위 표시 (화면설계서 W-03 #3, Figma 디자인 v0.3 "W-03_이벤트상세")
// - 이 이벤트의 ROI 다각형 점선과 왼쪽 위 ROI명
// - 이벤트 대상 1명의 bbox만 빨강. 다른 사람은 그리지 않는다(E-03은 대상만 준다). 신뢰도는 표시하지 않는다
// - 박스 라벨("대상 #n")은 W-01 실시간 박스와 같이 숨긴다(팀 결정, #156). Figma에는 라벨이 있다
// - 박스·다각형은 SVG(viewBox 0~1, 비율 무시)에 선 굵기 고정, ROI명은 HTML이라 글자 크기가 바뀌지 않는다
function ClipOverlay({ videoSize, roi, bbox }: ClipOverlayProps) {
  if (roi == null && bbox == null) return null
  const labelAt =
    roi != null && roi.polygon.length > 0
      ? {
          left: Math.min(...roi.polygon.map(([x]) => x)),
          top: Math.min(...roi.polygon.map(([, y]) => y)),
        }
      : null

  return (
    <VideoContainArea videoSize={videoSize}>
      <svg viewBox="0 0 1 1" preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible">
        {roi != null && (
          <polygon
            points={roi.polygon.map(([x, y]) => `${x},${y}`).join(' ')}
            fill="none"
            strokeWidth={1}
            strokeDasharray="4 3"
            vectorEffect="non-scaling-stroke"
            className="stroke-mute"
          />
        )}
        {bbox != null && (
          <rect
            x={bbox[0]}
            y={bbox[1]}
            width={bbox[2] - bbox[0]}
            height={bbox[3] - bbox[1]}
            fill="none"
            strokeWidth={2}
            vectorEffect="non-scaling-stroke"
            className="stroke-red"
          />
        )}
      </svg>
      {roi != null && labelAt != null && (
        <span
          style={{ left: `${labelAt.left * 100}%`, top: `${labelAt.top * 100}%` }}
          // 다각형 위쪽 끝이 영상 위 끝에 붙어 있으면(화면 전체 등) 다각형 안쪽에 쓴다
          className={`absolute px-1 text-[11px] leading-4 whitespace-nowrap text-mute ${labelAt.top < 0.05 ? '' : '-translate-y-full'}`}
        >
          {roi.name}
        </span>
      )}
    </VideoContainArea>
  )
}

export default ClipOverlay
