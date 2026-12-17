import { isRoiFull, type RoiDraft } from '../../lib/roiDraft.ts'

interface RoiCanvasProps {
  rois: readonly RoiDraft[]
  selectedKey: string | null
  onSelect: (roiKey: string) => void
}

/** 화면 전체 ROI는 화면 어디를 눌러도 고르게 되지 않도록 테두리 근처만 누를 수 있게 한다(px) */
const FULL_HIT_WIDTH = 12

// 편집 캔버스 (화면설계서 W-04 #3, Figma 디자인 v0.3 "W-04_ROI설정")
// - 고르지 않은 ROI는 점선과 왼쪽 위 이름, 고른 ROI는 실선·옅은 채움·"이름 · 선택됨" 칩과 꼭짓점 핸들
// - 다각형이나 이름을 누르면 그 ROI를 고른다. 화면 전체(roi-full)는 맨 아래에 그리고 테두리·이름으로만 고른다
// - 사용 안 함(enabled=false) ROI는 흐리게
// - 좌표는 0~1 (SVG viewBox 0~1, 비율 무시). 선 굵기는 화면 크기와 상관없이 고정
// 배경은 16:9 어두운 바탕. 카메라 정지 화면 캡처와 그리기·꼭짓점 편집은 3단계에서 붙인다
function RoiCanvas({ rois, selectedKey, onSelect }: RoiCanvasProps) {
  // 화면 전체를 먼저(아래 층), 고른 ROI를 마지막(위 층)에 그린다
  const ordered = [...rois].sort((a, b) => layer(a, selectedKey) - layer(b, selectedKey))
  const selected = rois.find((roi) => roi.key === selectedKey) ?? null

  return (
    <div className="relative aspect-video w-full overflow-hidden rounded-xl border border-line bg-panel">
      <svg viewBox="0 0 1 1" preserveAspectRatio="none" className="absolute inset-0 size-full">
        {ordered.map((roi) => {
          const isSelected = roi.key === selectedKey
          const full = isRoiFull(roi)
          const points = roi.polygon.map(([x, y]) => `${x},${y}`).join(' ')
          return (
            <g key={roi.key} className={roi.enabled ? '' : 'opacity-40'}>
              <polygon
                points={points}
                strokeWidth={isSelected ? 1.5 : 1}
                strokeDasharray={isSelected ? undefined : '4 3'}
                vectorEffect="non-scaling-stroke"
                pointerEvents={full ? 'none' : 'all'}
                onClick={full ? undefined : () => onSelect(roi.key)}
                className={`${isSelected ? 'fill-ivory/5 stroke-ivory' : 'fill-transparent stroke-mute'} ${full ? '' : 'cursor-pointer'}`}
              />
              {full && (
                <polygon
                  points={points}
                  fill="none"
                  stroke="transparent"
                  strokeWidth={FULL_HIT_WIDTH}
                  vectorEffect="non-scaling-stroke"
                  pointerEvents="stroke"
                  onClick={() => onSelect(roi.key)}
                  className="cursor-pointer"
                />
              )}
            </g>
          )
        })}
      </svg>

      {ordered.map((roi) => (
        <RoiLabel key={roi.key} roi={roi} selected={roi.key === selectedKey} onSelect={onSelect} />
      ))}

      {selected?.polygon.map(([x, y], i) => (
        <span
          key={i}
          aria-hidden
          style={{ left: `${x * 100}%`, top: `${y * 100}%` }}
          className="pointer-events-none absolute size-2 -translate-1/2 border border-ivory bg-night"
        />
      ))}
    </div>
  )
}

function layer(roi: RoiDraft, selectedKey: string | null): number {
  if (roi.key === selectedKey) return 2
  return isRoiFull(roi) ? 0 : 1
}

interface RoiLabelProps {
  roi: RoiDraft
  selected: boolean
  onSelect: (roiKey: string) => void
}

/** 다각형 왼쪽 위 안쪽의 이름. 누르면 그 ROI를 고른다 */
function RoiLabel({ roi, selected, onSelect }: RoiLabelProps) {
  if (roi.polygon.length === 0) return null
  const left = Math.min(...roi.polygon.map(([x]) => x))
  const top = Math.min(...roi.polygon.map(([, y]) => y))
  const name = roi.name.trim() || '이름 없음'
  return (
    <button
      type="button"
      tabIndex={-1}
      onClick={() => onSelect(roi.key)}
      style={{ left: `${left * 100}%`, top: `${top * 100}%` }}
      className={`absolute mt-1.5 ml-1.5 rounded-sm px-1 text-[11px] leading-4 whitespace-nowrap ${
        selected ? 'bg-ivory font-bold text-night' : 'text-mute hover:text-ivory'
      } ${roi.enabled ? '' : 'opacity-40'}`}
    >
      {selected ? `${name} · 선택됨` : name}
    </button>
  )
}

export default RoiCanvas
