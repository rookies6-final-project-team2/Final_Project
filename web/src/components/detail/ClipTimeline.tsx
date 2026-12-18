import type { CSSProperties } from 'react'
import { formatClock, positionRatio, type TimelineMarker } from '../../lib/clipTimeline.ts'
import { formatKstTime } from '../../lib/time.ts'
import type { TimeRange } from '../../types/eventDetail.ts'

interface ClipTimelineProps {
  /** 재생 범위 (clip.start_at ~ clip.end_at). 시간축 전체 */
  range: TimeRange
  markers: TimelineMarker[]
  /** 녹화 공백 (clip.gaps). 빗금 */
  gaps: TimeRange[]
  /** 이벤트 구간 (진입 ~ 종료, 진행 중이면 발생). 빨강 */
  eventRange: TimeRange
  /** 지금 재생 시각. 재생할 영상이 없으면 null */
  currentTs: number | null
  /** 위치 이동. 없으면 시간축을 움직일 수 없다 */
  onSeek?: (ts: number) => void
}

/** 녹화 공백 빗금 (Tailwind 테마 색 변수) */
const hatchStyle: CSSProperties = {
  backgroundImage:
    'repeating-linear-gradient(135deg, var(--color-faint) 0 2px, transparent 2px 5px)',
}

/** 가까운 표시끼리 글자가 겹치지 않게 아래 줄로 내리는 기준 (시간축 폭 대비) */
const LABEL_MIN_GAP = 0.09

// 시간축 (화면설계서 W-03 #4, Figma 디자인 v0.3 "W-03_이벤트상세")
// - 막대: 이벤트 구간 빨강 · 지난 재생 흰색 · 녹화 공백 빗금 · 재생 위치 점
// - 아래 표시: −10초, 진입, 발생, 종료, +10초 (진입·발생·종료는 시각 함께)
// - 드래그·클릭·방향키로 이동(range 입력). 공백으로 옮기면 재생기가 다음 구간 시작으로 넘긴다
// TODO(임시 규칙, #164): 표시가 가까우면 두 줄로 나눈다. Figma는 한 줄 예시뿐이다
function ClipTimeline({ range, markers, gaps, eventRange, currentTs, onSeek }: ClipTimelineProps) {
  const duration = Math.max(0, range.end_at - range.start_at)
  const pct = (ts: number) => `${positionRatio(range, ts) * 100}%`
  const span = (from: number, to: number): CSSProperties => ({
    left: pct(from),
    width: `${(positionRatio(range, to) - positionRatio(range, from)) * 100}%`,
  })

  // 표시 줄 나누기: 바로 앞 표시(같은 줄)와 너무 가까우면 다음 줄
  const lastOnRow = [-Infinity, -Infinity]
  const placed = markers.map((marker, i) => {
    const ratio = positionRatio(range, marker.ts)
    const row = ratio - lastOnRow[0] >= LABEL_MIN_GAP ? 0 : 1
    lastOnRow[row] = ratio
    const align = i === 0 ? 'start' : i === markers.length - 1 ? 'end' : 'center'
    const withTime = marker.key !== 'pre' && marker.key !== 'post'
    return { marker, ratio, row, align, text: withTime ? `${marker.label} ${formatKstTime(marker.ts)}` : marker.label }
  })
  const rows = Math.max(...placed.map((p) => p.row)) + 1

  return (
    <div className="flex flex-col gap-1.5">
      <div className="relative h-4">
        {/* 막대 */}
        <div className="absolute inset-x-0 top-1/2 h-1 -translate-y-1/2 rounded-full bg-line2">
          <div className="absolute inset-y-0 bg-red/70" style={span(eventRange.start_at, eventRange.end_at)} />
          {currentTs != null && <div className="absolute inset-y-0 left-0 bg-ivory" style={{ width: pct(currentTs) }} />}
          {gaps.map((gap) => (
            <div
              key={gap.start_at}
              title={`녹화 공백 ${formatKstTime(gap.start_at)} ~ ${formatKstTime(gap.end_at)}`}
              className="absolute -inset-y-1 bg-night"
              style={{ ...span(gap.start_at, gap.end_at), ...hatchStyle }}
            />
          ))}
        </div>
        {currentTs != null && (
          <div
            aria-hidden
            className="pointer-events-none absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-ivory shadow"
            style={{ left: pct(currentTs) }}
          />
        )}
        {onSeek && currentTs != null && duration > 0 && (
          <input
            type="range"
            aria-label="재생 위치"
            aria-valuetext={formatClock(currentTs - range.start_at)}
            min={0}
            max={duration}
            step={100}
            value={Math.min(duration, Math.max(0, currentTs - range.start_at))}
            onChange={(e) => onSeek(range.start_at + Number(e.target.value))}
            className="absolute inset-0 size-full cursor-pointer appearance-none opacity-0"
          />
        )}
      </div>

      {/* 표시 */}
      <div className="relative text-[11px] leading-4 text-faint tabular-nums" style={{ height: `${rows * 16}px` }}>
        {placed.map(({ marker, ratio, row, align, text }) => (
          <span
            key={marker.key}
            className={`absolute whitespace-nowrap ${
              align === 'start' ? '' : align === 'end' ? '-translate-x-full' : '-translate-x-1/2'
            }`}
            style={{ left: `${ratio * 100}%`, top: `${row * 16}px` }}
          >
            {text}
          </span>
        ))}
      </div>
    </div>
  )
}

export default ClipTimeline
