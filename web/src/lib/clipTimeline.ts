// W-03 시간축 계산 (화면설계서 W-03 #4, API 설계서 7.2 clip · 7.3)
// 시간축은 재생 범위 clip.start_at ~ clip.end_at 하나로 그리고, 연속 구간(segments)을 차례로 이어 재생한다
import type { EventDetail, TimeRange } from '../types/eventDetail.ts'
import type { PlayableSegment } from './clipSource.ts'

/** ts가 [start_at, end_at) 안에 있는지 */
export function inRange(ts: number, range: TimeRange): boolean {
  return ts >= range.start_at && ts < range.end_at
}

/** 재생 범위 안에서 ts의 위치 (0~1로 자름). 범위 길이가 0이면 0 */
export function positionRatio(range: TimeRange, ts: number): number {
  const length = range.end_at - range.start_at
  if (length <= 0) return 0
  return Math.min(1, Math.max(0, (ts - range.start_at) / length))
}

/**
 * ts를 재생할 구간 위치
 * - 구간 안이면 그 구간과 영상 시간(초)
 * - 공백이나 첫 구간 앞이면 다음 구간의 시작 (공백을 누르면 다음 구간으로 넘어감)
 * - 마지막 구간 뒤면 null
 */
export function seekTarget(
  segments: readonly PlayableSegment[],
  ts: number,
): { index: number; time: number } | null {
  for (let i = 0; i < segments.length; i++) {
    const segment = segments[i]
    if (ts < segment.start_at) return { index: i, time: 0 }
    if (ts < segment.end_at) return { index: i, time: (ts - segment.start_at) / 1000 }
  }
  return null
}

/** 재생 중인 구간과 영상 시간(초) → 절대 시각 (API 설계서 7.3: 구간 시작 시각 + video.currentTime × 1000) */
export function absoluteTime(segment: PlayableSegment, currentTime: number): number {
  return segment.start_at + currentTime * 1000
}

export interface TimelineMarker {
  key: 'pre' | 'entered' | 'started' | 'ended' | 'post'
  label: string
  ts: number
}

/**
 * 시간축 표시: −10초(재생 범위 시작), 진입, 발생, 종료, +10초(재생 범위 끝)
 * - 진행 중(ended_at=null)이면 종료 표시 없음
 * - 발생과 종료가 같은 시각(이탈 등 순간 이벤트)이면 "발생·종료" 하나로 합친다
 *   TODO(임시 규칙, #164): 합친 표시 문구는 문서에 없다
 */
export function timelineMarkers(
  detail: Pick<EventDetail, 'entered_at' | 'started_at' | 'ended_at'>,
  range: TimeRange,
): TimelineMarker[] {
  const instant = detail.ended_at != null && detail.ended_at === detail.started_at
  const markers: TimelineMarker[] = [
    { key: 'pre', label: '−10초', ts: range.start_at },
    { key: 'entered', label: '진입', ts: detail.entered_at },
    { key: 'started', label: instant ? '발생·종료' : '발생', ts: detail.started_at },
  ]
  if (detail.ended_at != null && !instant) markers.push({ key: 'ended', label: '종료', ts: detail.ended_at })
  markers.push({ key: 'post', label: '+10초', ts: range.end_at })
  return markers
}

/** 영상 시간 표기 "mm:ss" (재생 범위 시작부터 지난 시간, Figma 디자인 v0.3 "00:14 / 00:36") */
export function formatClock(ms: number): string {
  const totalSec = Math.max(0, Math.floor(ms / 1000))
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${pad(Math.floor(totalSec / 60))}:${pad(totalSec % 60)}`
}
