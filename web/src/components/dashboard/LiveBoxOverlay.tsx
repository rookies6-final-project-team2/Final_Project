import type { CSSProperties } from 'react'
import { useCameraBoxes } from '../../hooks/useLiveDetections.ts'
import type { LiveBox } from '../../lib/liveDetections.ts'

interface LiveBoxOverlayProps {
  cameraId: string
  /** 빨강 박스로 보일 track_id (강조 대상). 나머지는 흰색 박스 */
  highlight: ReadonlySet<number>
  /** 영상 원본 크기 (videoWidth·videoHeight). bbox는 이 크기 전체 기준 0~1 */
  videoSize: { width: number; height: number }
}

/**
 * 박스 라벨("#n", 강조 대상은 "대상 #n") 표시 여부. 현재 숨김(팀 결정, #156)
 * true로 바꾸면 2×2 타일·크게 보기 모두에 다시 보인다
 */
const SHOW_BOX_LABELS = false

/** 라벨을 박스 안쪽으로 넣는 기준: 박스 위쪽이 영상 위 끝에 가까우면 바깥 위에 둘 자리가 없다 */
const LABEL_INSIDE_TOP = 0.06
/** 라벨을 박스 오른쪽 끝에 맞추는 기준: 박스 왼쪽이 영상 오른쪽 끝에 가까우면 라벨이 잘린다 */
const LABEL_ALIGN_RIGHT = 0.85

// 실시간 영상 위 검출 박스 (화면설계서 W-01 #4·#14, API 설계서 4.1)
// - 모든 사람은 흰색 박스, 강조 대상은 빨강 박스. 신뢰도는 표시하지 않는다(12/10)
// - 라벨("#n", "대상 #n")은 현재 숨김(팀 결정). SHOW_BOX_LABELS로 켜고 끈다
// - track_id가 없는 박스는 저장소에서 버려 여기 오지 않는다
// - object-contain 여백 맞춤: 영상이 실제로 그려지는 영역(가로·세로 중 맞닿는 쪽에 맞춘 크기)을 CSS로 만들고
//   그 안에 0~1 좌표로 그린다. 크기 = min(상자 폭, 상자 높이 × 원본 비율) (cqw·cqh는 이 오버레이 상자 기준)
// - 박스는 SVG(viewBox 0~1, 비율 무시)에 테두리 굵기 고정, 라벨은 HTML이라 글자 크기가 화면 크기에 따라 바뀌지 않는다
// - 부모 영상 상자 안에서 칩·배지보다 먼저 그려 아래 층에 두고, 마우스 입력은 받지 않는다
function LiveBoxOverlay({ cameraId, highlight, videoSize }: LiveBoxOverlayProps) {
  const boxes = useCameraBoxes(cameraId)
  if (boxes.length === 0) return null

  // 강조 대상을 맨 위에 그린다 (그 밖에는 저장소 순서: track_id 순)
  const isHighlight = (box: LiveBox) => highlight.has(box.trackId)
  const ordered = [...boxes.filter((b) => !isHighlight(b)), ...boxes.filter(isHighlight)]
  const { width, height } = videoSize
  const areaStyle: CSSProperties = {
    width: `min(100cqw, calc(100cqh * ${width} / ${height}))`,
    aspectRatio: `${width} / ${height}`,
  }

  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 flex items-center justify-center [container-type:size]">
      <div style={areaStyle} className="relative">
        <svg viewBox="0 0 1 1" preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible">
          {ordered.map((box) => {
            const [x1, y1, x2, y2] = box.bbox
            return (
              <rect
                key={box.key}
                x={x1}
                y={y1}
                width={x2 - x1}
                height={y2 - y1}
                fill="none"
                strokeWidth={2}
                vectorEffect="non-scaling-stroke"
                className={isHighlight(box) ? 'stroke-red' : 'stroke-ivory'}
              />
            )
          })}
        </svg>
        {SHOW_BOX_LABELS &&
          ordered.map((box) => {
            const [x1, y1, x2] = box.bbox
            const highlighted = isHighlight(box)
            const inside = y1 < LABEL_INSIDE_TOP
            const alignRight = x1 > LABEL_ALIGN_RIGHT
            const style: CSSProperties = {
              top: `${y1 * 100}%`,
              ...(alignRight ? { right: `${(1 - x2) * 100}%` } : { left: `${x1 * 100}%` }),
              // 바깥 위(기본) 또는 박스 안쪽 위
              transform: inside ? undefined : 'translateY(-100%)',
            }
            return (
              <span
                key={box.key}
                style={style}
                className={`absolute px-1 text-[11px] leading-4 font-bold whitespace-nowrap tabular-nums ${
                  highlighted ? 'bg-red text-ivory' : 'bg-ivory text-night'
                }`}
              >
                {highlighted ? `대상 #${box.trackId}` : `#${box.trackId}`}
              </span>
            )
          })}
      </div>
    </div>
  )
}

export default LiveBoxOverlay
