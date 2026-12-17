// 관제 라벨 타입 (API 설계서 2.4 OperatorLabel / FalsePositiveType, 7.5 L-01)
// 서버가 문서에 없는 오탐 종류를 보내도 화면이 깨지지 않도록 표시 매핑에서 기본값을 둔다 (lib/labelReview.ts)
import type { OperatorLabel } from './event.ts'

/** 오탐 객체 종류. 테스트 카메라 운영 후 목록이 바뀔 수 있다 (API 설계서 12장) */
export type FalsePositiveType =
  | 'mannequin'
  | 'image_screen'
  | 'reflection_shadow'
  | 'object'
  | 'animal'
  | 'other'

/** L-01 PUT /events/{event_id}/label 요청. false_positive_type은 FALSE_POSITIVE일 때 필수, memo는 선택 */
export interface LabelPutRequest {
  label: OperatorLabel
  false_positive_type: FalsePositiveType | null
  memo: string | null
}

/** L-01 PUT 응답 200 */
export interface LabelPutResponse {
  event_id: string
  label: OperatorLabel
  false_positive_type: FalsePositiveType | null
  memo: string | null
  labeled_by: string | null
  labeled_at: number | null
}
