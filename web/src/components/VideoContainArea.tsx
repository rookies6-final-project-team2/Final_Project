import type { CSSProperties, ReactNode } from 'react'

interface VideoContainAreaProps {
  /** 영상 원본 크기 (videoWidth·videoHeight). 0~1 좌표는 이 크기 전체 기준 */
  videoSize: { width: number; height: number }
  children: ReactNode
}

// object-contain으로 그린 영상 위에 0~1 좌표 오버레이를 겹치는 영역 (W-01 실시간 박스, W-03 녹화 영상 bbox·ROI)
// 영상이 실제로 그려지는 영역(가로·세로 중 맞닿는 쪽에 맞춘 크기)을 CSS로 만들고 자식은 그 안에 절대 위치로 그린다
// 크기 = min(상자 폭, 상자 높이 × 원본 비율) (cqw·cqh는 이 오버레이 상자 기준)
// 부모 영상 상자 안에서 칩·배지보다 먼저 그려 아래 층에 두고, 마우스 입력은 받지 않는다
function VideoContainArea({ videoSize, children }: VideoContainAreaProps) {
  const { width, height } = videoSize
  const areaStyle: CSSProperties = {
    width: `min(100cqw, calc(100cqh * ${width} / ${height}))`,
    aspectRatio: `${width} / ${height}`,
  }

  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 flex items-center justify-center [container-type:size]">
      <div style={areaStyle} className="relative">
        {children}
      </div>
    </div>
  )
}

export default VideoContainArea
