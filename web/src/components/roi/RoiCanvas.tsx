import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react'
import { isRoiFull, normalizePoint, type RoiDraft } from '../../lib/roiDraft.ts'
import type { RoiPoint } from '../../types/roi.ts'
import type { CanvasMode } from './RoiToolbar.tsx'

interface RoiCanvasProps {
  rois: readonly RoiDraft[]
  selectedKey: string | null
  mode: CanvasMode
  /** 저장 중: 누르기·끌기·단축키를 받지 않는다 */
  disabled: boolean
  /** 캔버스 비율 = 영상(정지 화면) 원본 크기. 0~1 좌표는 이 크기 전체 기준 */
  frameSize: { width: number; height: number }
  /** 정지 화면 이미지 주소. 없으면 어두운 바탕 */
  background: string | null
  onSelect: (roiKey: string) => void
  /** 그리기 완료(첫 점을 누르거나 Enter, 꼭짓점 3개 이상) */
  onFinishDraw: (polygon: RoiPoint[]) => void
  /** Esc: 그리기·꼭짓점 편집을 끝내고 고르기로 */
  onExitMode: () => void
  /** 꼭짓점 끌기 시작 (되돌리기 기록) */
  onDragStart: () => void
  onMoveVertex: (index: number, point: RoiPoint) => void
  onInsertVertex: (index: number, point: RoiPoint) => void
  /** 꼭짓점 삭제. 지울 수 없으면(3개) false */
  onRemoveVertex: (index: number) => boolean
  onUndo: () => void
  /** 도구 막대 경고 문구. null이면 지운다 */
  onWarn: (message: string | null) => void
}

/** 첫 점을 누른 것으로 보는 거리(px) */
const CLOSE_DISTANCE_PX = 10
/** 화면 전체 ROI는 화면 어디를 눌러도 고르게 되지 않도록 테두리 근처만 누를 수 있게 한다(px) */
const FULL_HIT_WIDTH = 16
/** 선 두께(px). 그리는 중인 점선은 고르지 않은 ROI와 같다 */
const STROKE_SELECTED = 2
const STROKE_NORMAL = 1
/** 선 아래 어두운 바깥선은 선보다 이만큼 두껍다 (밝은 바닥·IR 영상 모두에서 선이 보이게) */
const HALO_EXTRA = 2
/** TODO(임시 문구, #185): 꼭짓점 최소 개수 안내는 화면설계서에 없다 */
const MIN_VERTEX_WARNING = '꼭짓점은 3개 이상이어야 합니다.'

/** 입력칸·팝업에서 누른 키는 캔버스 단축키로 쓰지 않는다 */
function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  return target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName) || target.closest('dialog') != null
}

const pct = (v: number) => `${v * 100}%`

// 편집 캔버스 (화면설계서 W-04 #2·#3, Figma 디자인 v0.3 "W-04_ROI설정")
// - 고르기: 다각형이나 이름을 누르면 그 ROI를 고른다. 화면 전체(roi-full)는 맨 아래에 그리고 테두리·이름으로만 고른다
// - 새 ROI 그리기: 누를 때마다 꼭짓점 추가, 첫 점을 누르거나 Enter면 완료(3개 이상). Esc 취소, Ctrl+Z는 마지막 점 지우기
// - 꼭짓점 편집: 고른 ROI의 꼭짓점을 끌어 옮기고, 변 가운데 점을 끌어 꼭짓점 추가, 고른 꼭짓점은 Delete로 삭제(3개 미만 불가)
// - Ctrl+Z: 되돌리기 (입력칸 밖에서)
// - ROI 선·채움은 강조색(amber). 선 아래에 반투명 어두운 바깥선을 깔아 밝은 바닥·IR 영상 모두에서 보이게 한다
//   고르지 않은 ROI는 점선 1px·채움 25%, 고른 ROI는 실선 2px·채움 35%·"이름 · 선택됨". 이름표는 어두운 반투명 바탕
//   화면 전체는 채우지 않는다(영상 전체가 덮임). 사용 안 함은 흐리게
// - 좌표는 0~1로 자르고 소수 4자리 (자기 교차는 검사하지 않음, 2026-12-17 결정)
function RoiCanvas(props: RoiCanvasProps) {
  const { rois, selectedKey, mode, disabled, frameSize, background, onSelect } = props
  const boxRef = useRef<HTMLDivElement>(null)
  const [drawPoints, setDrawPoints] = useState<RoiPoint[]>([])
  const [hover, setHover] = useState<RoiPoint | null>(null)
  const [selectedVertex, setSelectedVertex] = useState<number | null>(null)
  const [dragging, setDragging] = useState<number | null>(null)

  // 도구·고른 ROI가 바뀌면 그리던 점과 고른 꼭짓점을 비운다 (렌더 중에 맞춤)
  const [prev, setPrev] = useState({ mode, selectedKey })
  if (prev.mode !== mode || prev.selectedKey !== selectedKey) {
    setPrev({ mode, selectedKey })
    setDrawPoints([])
    setHover(null)
    setSelectedVertex(null)
    setDragging(null)
  }

  const ordered = [...rois].sort((a, b) => layer(a, selectedKey) - layer(b, selectedKey))
  const selected = rois.find((roi) => roi.key === selectedKey) ?? null
  const editing = mode === 'edit' && selected != null

  const toPoint = (e: { clientX: number; clientY: number }): RoiPoint => {
    const rect = boxRef.current!.getBoundingClientRect()
    return normalizePoint([(e.clientX - rect.left) / rect.width, (e.clientY - rect.top) / rect.height])
  }

  const nearFirstPoint = (e: { clientX: number; clientY: number }): boolean => {
    if (drawPoints.length < 3) return false
    const rect = boxRef.current!.getBoundingClientRect()
    const [x, y] = drawPoints[0]
    return Math.hypot(e.clientX - (rect.left + x * rect.width), e.clientY - (rect.top + y * rect.height)) <= CLOSE_DISTANCE_PX
  }

  const finishDraw = () => {
    if (drawPoints.length < 3) return
    props.onFinishDraw(drawPoints)
    setDrawPoints([])
    setHover(null)
  }

  const onPointerDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (mode !== 'draw' || e.button !== 0) return
    e.preventDefault()
    if (nearFirstPoint(e)) finishDraw()
    else {
      setDrawPoints((points) => [...points, toPoint(e)])
      props.onWarn(null)
    }
  }

  const onPointerMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (mode === 'draw') setHover(toPoint(e))
    else if (dragging != null) props.onMoveVertex(dragging, toPoint(e))
  }

  const endDrag = () => setDragging(null)

  /** 꼭짓점·변 가운데 핸들에서 끌기 시작. 포인터는 캔버스가 잡아 밖으로 나가도 이어진다 */
  const startDrag = (e: ReactPointerEvent, index: number, insertAt?: RoiPoint) => {
    if (e.button !== 0) return
    e.stopPropagation()
    e.preventDefault()
    boxRef.current?.setPointerCapture(e.pointerId)
    if (insertAt != null) props.onInsertVertex(index, insertAt)
    else props.onDragStart()
    setDragging(index)
    setSelectedVertex(index)
    props.onWarn(null)
  }

  // 키보드: Esc·Enter·Delete·Ctrl+Z (입력칸·팝업 밖에서만)
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (disabled || e.isComposing || isTypingTarget(e.target) || document.querySelector('dialog[open]') != null) return
      const key = e.key.toLowerCase()
      if ((e.ctrlKey || e.metaKey) && !e.shiftKey && key === 'z') {
        e.preventDefault()
        if (mode === 'draw' && drawPoints.length > 0) setDrawPoints((points) => points.slice(0, -1))
        else props.onUndo()
      } else if (e.key === 'Escape') {
        if (mode === 'draw' && drawPoints.length > 0) setDrawPoints([])
        else if (mode !== 'select') props.onExitMode()
      } else if (e.key === 'Enter' && mode === 'draw' && drawPoints.length >= 3) {
        e.preventDefault()
        finishDraw()
      } else if ((e.key === 'Delete' || e.key === 'Backspace') && editing && selectedVertex != null) {
        e.preventDefault()
        if (props.onRemoveVertex(selectedVertex)) setSelectedVertex(null)
        else props.onWarn(MIN_VERTEX_WARNING)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  })

  const drawPreview = hover != null && drawPoints.length > 0 ? [...drawPoints, hover] : drawPoints
  const closable = drawPoints.length >= 3

  return (
    <div
      ref={boxRef}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={endDrag}
      onPointerCancel={endDrag}
      onPointerLeave={() => setHover(null)}
      style={{ aspectRatio: `${frameSize.width} / ${frameSize.height}` }}
      className={`relative w-full touch-none overflow-hidden rounded-lg bg-night select-none ${
        mode === 'draw' ? 'cursor-crosshair' : ''
      } ${disabled ? 'pointer-events-none' : ''}`}
    >
      {background != null && (
        <img
          src={background}
          alt=""
          draggable={false}
          className="pointer-events-none absolute inset-0 size-full object-fill"
        />
      )}

      <svg viewBox="0 0 1 1" preserveAspectRatio="none" className="absolute inset-0 size-full">
        {ordered.map((roi) => {
          const isSelected = roi.key === selectedKey
          const full = isRoiFull(roi)
          const points = roi.polygon.map(([x, y]) => `${x},${y}`).join(' ')
          const clickable = mode !== 'draw' && !full
          return (
            <g key={roi.key} className={roi.enabled ? '' : 'opacity-40'}>
              {/* 어두운 바깥선 (점선이어도 끊지 않아 틈에서도 바탕과 구분된다) */}
              <polygon
                points={points}
                fill="none"
                strokeWidth={(isSelected ? STROKE_SELECTED : STROKE_NORMAL) + HALO_EXTRA}
                strokeLinejoin="round"
                vectorEffect="non-scaling-stroke"
                pointerEvents="none"
                className="stroke-night/60"
              />
              <polygon
                points={points}
                strokeWidth={isSelected ? STROKE_SELECTED : STROKE_NORMAL}
                strokeDasharray={isSelected ? undefined : '8 5'}
                strokeLinejoin="round"
                vectorEffect="non-scaling-stroke"
                pointerEvents={clickable ? 'all' : 'none'}
                onClick={clickable ? () => onSelect(roi.key) : undefined}
                className={`${roiFillClass(isSelected, full)} stroke-amber ${clickable ? 'cursor-pointer' : ''}`}
              />
              {full && mode !== 'draw' && (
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

        {mode === 'draw' && drawPreview.length > 1 && (
          <g pointerEvents="none">
            <polyline
              points={drawPreview.map(([x, y]) => `${x},${y}`).join(' ')}
              fill="none"
              strokeWidth={STROKE_NORMAL + HALO_EXTRA}
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
              className="stroke-night/60"
            />
            <polyline
              points={drawPreview.map(([x, y]) => `${x},${y}`).join(' ')}
              fill="none"
              strokeWidth={STROKE_NORMAL}
              strokeDasharray="8 5"
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
              className="stroke-amber"
            />
          </g>
        )}
      </svg>

      {mode !== 'draw' &&
        ordered.map((roi) => (
          <RoiLabel key={roi.key} roi={roi} selected={roi.key === selectedKey} onSelect={onSelect} />
        ))}

      {/* 고른 ROI의 꼭짓점. 꼭짓점 편집 때만 끌 수 있다 */}
      {selected != null &&
        mode !== 'draw' &&
        selected.polygon.map(([x, y], i) => (
          <span
            key={i}
            aria-hidden
            onPointerDown={editing ? (e) => startDrag(e, i) : undefined}
            style={{ left: pct(x), top: pct(y) }}
            className={`absolute -translate-1/2 border-2 border-amber shadow-[0_0_0_1px] shadow-night/60 ${
              editing
                ? `size-3.5 cursor-move ${selectedVertex === i ? 'bg-amber' : 'bg-night'}`
                : 'pointer-events-none size-2.5 bg-night'
            }`}
          />
        ))}

      {/* 꼭짓점 편집: 변 가운데 점을 끌면 꼭짓점이 생긴다 */}
      {editing &&
        selected.polygon.map(([x, y], i) => {
          const [nx, ny] = selected.polygon[(i + 1) % selected.polygon.length]
          const mid: RoiPoint = [(x + nx) / 2, (y + ny) / 2]
          return (
            <span
              key={`mid-${i}`}
              aria-hidden
              onPointerDown={(e) => startDrag(e, i + 1, mid)}
              style={{ left: pct(mid[0]), top: pct(mid[1]) }}
              className="absolute size-3 -translate-1/2 cursor-copy rounded-full border-2 border-amber/80 bg-night/80"
            />
          )
        })}

      {/* 그리는 중인 꼭짓점. 첫 점은 크게(누르면 완료) */}
      {mode === 'draw' &&
        drawPoints.map(([x, y], i) => (
          <span
            key={i}
            aria-hidden
            style={{ left: pct(x), top: pct(y) }}
            className={`pointer-events-none absolute -translate-1/2 border-2 border-amber shadow-[0_0_0_1px] shadow-night/60 ${
              i === 0 && closable ? 'size-4 rounded-full bg-amber/40' : 'size-2.5 bg-night'
            }`}
          />
        ))}
    </div>
  )
}

/** 다각형 안쪽 채움. 화면 전체는 채우지 않는다 */
function roiFillClass(selected: boolean, full: boolean): string {
  if (full) return selected ? 'fill-amber/5' : 'fill-transparent'
  return selected ? 'fill-amber/35' : 'fill-amber/25'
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

/** 이름표 한 줄 높이(px): 글자 13px·줄 높이 20px + 위아래 여백 2px·테두리 1px + 다각형 안쪽 띄움 8px */
const LABEL_BLOCK_PX = 34
/** 오른쪽 끝 가까이에 있는 다각형도 이름표가 이만큼은 보이게 왼쪽으로 당긴다(px). 더 길면 말줄임 */
const LABEL_MIN_ROOM_PX = 160

/**
 * 다각형 왼쪽 위 안쪽의 이름. 누르면 그 ROI를 고른다
 * - 캔버스 밖으로 잘리지 않게: 시작 위치를 오른쪽·아래 끝에서 당기고(CSS min), 캔버스 오른쪽 끝까지를 넘으면 말줄임
 * - 고른 ROI는 강조색(amber) 테두리·글자, 나머지는 어두운 반투명 바탕에 ivory 글자(테두리 자리는 비워 크기를 맞춤)
 */
function RoiLabel({ roi, selected, onSelect }: RoiLabelProps) {
  if (roi.polygon.length === 0) return null
  const left = Math.min(...roi.polygon.map(([x]) => x))
  const top = Math.min(...roi.polygon.map(([, y]) => y))
  const name = roi.name.trim() || '이름 없음'
  return (
    <div
      style={{
        left: `min(${pct(left)}, calc(100% - ${LABEL_MIN_ROOM_PX}px))`,
        top: `min(${pct(top)}, calc(100% - ${LABEL_BLOCK_PX}px))`,
      }}
      className="pointer-events-none absolute right-0 flex px-2 pt-2"
    >
      <button
        type="button"
        tabIndex={-1}
        onClick={() => onSelect(roi.key)}
        title={name}
        className={`pointer-events-auto min-w-0 truncate rounded border px-2 py-0.5 text-[13px] leading-5 font-semibold ${
          selected ? 'border-amber bg-night/85 text-amber' : 'border-transparent bg-night/75 text-ivory hover:text-amber'
        } ${roi.enabled ? '' : 'opacity-40'}`}
      >
        {selected ? `${name} · 선택됨` : name}
      </button>
    </div>
  )
}

export default RoiCanvas
