import type { AppearanceStatus, DispatchListStatus, EventType } from './dispatch'

// 이벤트 상세 타입 (API 설계서 7.2 E-02). 앱이 쓰는 필드만 적는다. 시각은 UTC epoch 밀리초

/** 근거 프레임. url은 presigned URL이고, 업로드 전에는 403이나 404가 온다 */
export interface EventSnapshot {
  ts: number
  url: string
  /** 대상의 [x1, y1, x2, y2]. 영상 크기 대비 0~1 */
  bbox: [number, number, number, number]
}

/** 배회·쓰러짐의 구간 판정. 침입·이탈은 clip_assessment가 null이다 */
export interface ClipAssessment {
  /** 판정에 성공하기 전에는 null */
  last_success: { summary: string | null; description: string | null } | null
}

export interface EventDetail {
  event_id: string
  type: EventType
  camera_name: string
  started_at: number
  /** 즉시 판정. 결과가 없으면 summary가 null */
  quick: { summary: string | null }
  /** TODO(인상착의 형식, #292): 구조가 문서에 없어 설명 문장이 description에 온다고 가정한다 */
  appearance: { description: string } | null
  snapshot: EventSnapshot | null
  clip_assessment: ClipAssessment | null
  /** 요원은 배치된 출동의 이벤트만 볼 수 있어 null이 아니다 */
  dispatch: {
    dispatch_id: string
    status: DispatchListStatus
    /** 같은 출동에 묶인 이벤트. 이 이벤트도 들어 있다 */
    event_ids: string[]
    completed_at: number | null
    appearance_status: AppearanceStatus | null
  }
}
