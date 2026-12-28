// 이벤트 표 열 정의. 각 그룹 상자의 열 이름 줄과 모든 행(묶음 행 포함)이 같은 값을 써서 세 상자의 열이 맞는다
// 순서: 발생 시각, 종류, 카메라, 관제 판단, 출동 권고, VLM 요약, 완료 시각
// VLM 요약만 남는 폭(1fr)을 쓰고 나머지는 고정 폭
// 1536px 미만: 1280px 화면에서도 VLM 요약 폭이 남도록 줄인 폭과 간격 24px
// 1536px 이상: 170·100·200·160·120·1fr·170, 간격 32px
export const eventGridCols =
  'grid grid-cols-[136px_64px_168px_120px_80px_minmax(0,1fr)_136px] gap-x-6 2xl:grid-cols-[170px_100px_200px_160px_120px_minmax(0,1fr)_170px] 2xl:gap-x-8 items-center px-3'

/** VLM 요약 칸 왼쪽 여백(1536 미만 16px, 이상 24px). 출동 권고 열과 띄운다. 열 이름·값이 같이 쓴다 */
export const SUMMARY_PAD = 'pl-4 2xl:pl-6'

export type ColumnKey =
  | 'startedAt'
  | 'type'
  | 'camera'
  | 'review'
  | 'dispatch'
  | 'summary'
  | 'reviewedAt'

export type ColumnAlign = 'center' | 'left'

export interface EventColumn {
  key: ColumnKey
  name: string
  /** 관제 판단·VLM 요약은 왼쪽, 나머지는 열 이름·값 모두 가운데 */
  align: ColumnAlign
  /** 열 이름 칸에 더 붙일 클래스 */
  className?: string
}

export const EVENT_COLUMNS: EventColumn[] = [
  { key: 'startedAt', name: '발생 시각', align: 'center' },
  { key: 'type', name: '종류', align: 'center' },
  { key: 'camera', name: '카메라', align: 'center' },
  { key: 'review', name: '관제 판단', align: 'left' },
  { key: 'dispatch', name: '출동 권고', align: 'center' },
  { key: 'summary', name: 'VLM 요약', align: 'left', className: SUMMARY_PAD },
  { key: 'reviewedAt', name: '완료 시각', align: 'center' },
]

/** 행 칸이 열 이름과 같은 정렬을 쓰도록 열 정의에서 읽는다 */
export function columnAlign(key: ColumnKey): ColumnAlign {
  return EVENT_COLUMNS.find((c) => c.key === key)?.align ?? 'center'
}

/** 행 높이(px). EventRow의 h-10과 같아야 한다 (위쪽 구분선 포함, border-box) */
export const EVENT_ROW_HEIGHT_PX = 40

/** 확인 필요·오탐 의심 그룹 상자에 한 번에 보이는 최소 행 수 (화면설계서 W-02 #5). 넘으면 상자 안에서 스크롤 */
const MIN_VISIBLE_ROWS = 6

/**
 * 그룹 상자의 행 영역 최대 높이(CSS). 최소 6행이고, 화면이 높으면 남는 높이를 그룹 수로 나눠 행 단위로 늘린다(#263)
 * 행 영역 밖 높이: 위쪽 201px(헤더 60 + 본문 여백 24 + 탭 49 + 필터 36 + 간격 16×2) + 아래 여백 24
 *   + 그룹마다 74px(제목 26 + 간격 10 + 열 이름 줄·테두리 약 38) + 그룹 사이 24px + 접힌 판단 완료 제목 줄 50px(간격 24 + 26)
 */
export function groupRowsMaxHeight(groupCount: number, hasDoneRow: boolean): string {
  const count = Math.max(groupCount, 1)
  const outside = 201 + 24 + 74 * count + 24 * (count - 1) + (hasDoneRow ? 50 : 0)
  const min = MIN_VISIBLE_ROWS * EVENT_ROW_HEIGHT_PX
  return `max(${min}px, round(down, (100dvh - ${outside}px) / ${count}, ${EVENT_ROW_HEIGHT_PX}px))`
}
