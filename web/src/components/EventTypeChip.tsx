import { typeLabel, typeTone } from '../lib/eventDisplay.ts'
import StatusChip from './StatusChip.tsx'

// 이벤트 종류 칩. W-01 선택 머리줄·확인 팝업, W-03 제목, W-04 규칙 카드가 함께 쓴다
// 테두리 칩이고 침입만 빨강, 나머지는 회색 (카드·목록의 종류 글자 색과 같은 규칙)
function EventTypeChip({ type }: { type: string | null | undefined }) {
  return <StatusChip label={typeLabel(type)} tone={typeTone(type)} />
}

export default EventTypeChip
