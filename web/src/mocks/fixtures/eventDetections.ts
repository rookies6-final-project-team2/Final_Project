import type { EventDetail } from '../../types/eventDetail.ts'
import type { Bbox, DetectionFrame, EventDetections } from '../../types/eventDetections.ts'

// 화면 확인용 추가 데이터 (원본 mock 아님): E-03 이벤트 대상 한 명의 검출 (API 설계서 7.3)
// E-02 상세(toEventDetail)의 재생 범위에서 대상이 화면을 가로질러 걷는 합성 좌표를 만든다
// - 녹화가 ready가 아니면 frames=[]이고 재생 범위 전체가 공백 (백엔드 W-03 개발용 조회 서버와 같음)
// - 진입 3초 전 ~ 종료(진행 중이면 발생) 3초 뒤에만 대상이 보이고, 그 밖은 bbox=null
// - 발생 1초 뒤부터 1초 동안 검출 공백, 녹화 공백(clip.gaps) 안에는 프레임 없음

/** 프레임 간격 (10fps) */
const FRAME_MS = 100
const VISIBLE_MARGIN_MS = 3000
/** 대상 박스 크기와 이동 경로 (0~1) */
const BOX_W = 0.08
const BOX_H = 0.3
const PATH = { fromX: 0.18, toX: 0.62, fromY: 0.55, toY: 0.58 }

export function toEventDetections(detail: EventDetail): EventDetections {
  const result = { event_id: detail.event_id, width: 1280, height: 720 }
  const clip = detail.clip
  if (clip == null) return { ...result, frames: [], gaps: [] }
  if (clip.status !== 'ready') {
    return { ...result, frames: [], gaps: [{ start_ts: clip.start_at, end_ts: clip.end_at }] }
  }

  const visibleFrom = detail.entered_at - VISIBLE_MARGIN_MS
  const visibleTo = (detail.ended_at ?? detail.started_at) + VISIBLE_MARGIN_MS
  const gaps = [{ start_ts: detail.started_at + 1000, end_ts: detail.started_at + 2000 }]

  const frames: DetectionFrame[] = []
  for (let ts = clip.start_at; ts < clip.end_at; ts += FRAME_MS) {
    if (gaps.some((g) => ts >= g.start_ts && ts < g.end_ts)) continue
    if (clip.gaps.some((g) => ts >= g.start_at && ts < g.end_at)) continue
    const visible = ts >= visibleFrom && ts <= visibleTo
    frames.push({ ts, bbox: visible ? boxAt((ts - visibleFrom) / (visibleTo - visibleFrom)) : null, conf: visible ? 0.9 : null })
  }
  return { ...result, frames, gaps }
}

/** 경로 위 t(0~1)의 박스. 좌표는 소수 4자리 (API 설계서 2.2) */
function boxAt(t: number): Bbox {
  const round = (n: number) => Math.round(n * 10000) / 10000
  const x = PATH.fromX + (PATH.toX - PATH.fromX) * t
  const y = PATH.fromY + (PATH.toY - PATH.fromY) * t
  return [round(x), round(y - BOX_H / 2), round(x + BOX_W), round(y + BOX_H / 2)]
}
