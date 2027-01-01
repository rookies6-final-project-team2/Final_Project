// E-03 GET /events/{event_id}/detections 응답 타입 (API 설계서 7.3)
// 이벤트 대상 한 명(이벤트의 track_id)의 재생 범위 검출. 같은 카메라의 다른 사람은 오지 않는다

/** [x1, y1, x2, y2], 영상 크기 대비 0~1 */
export type Bbox = [number, number, number, number]

export interface DetectionFrame {
  /** 프레임 시각 (UTC epoch 밀리초) */
  ts: number
  /** 처리한 프레임에서 대상이 보이지 않으면 null */
  bbox: Bbox | null
  /** 신뢰도. 화면에는 표시하지 않는다 (화면설계서 3.1) */
  conf: number | null
}

/** 검출 공백. 이 안에서는 이전 박스를 숨긴다 */
export interface DetectionGap {
  start_ts: number
  end_ts: number
}

export interface EventDetections {
  event_id: string
  /** 전달 영상 해상도. 대상의 검출 원본이 하나도 없으면(만료·미저장) null (API 설계서 7.3) */
  width: number | null
  height: number | null
  frames: DetectionFrame[]
  gaps: DetectionGap[]
}
