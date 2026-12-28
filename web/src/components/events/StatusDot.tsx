import type { Tone } from '../../lib/eventDisplay.ts'
import type { ColumnAlign } from './eventColumns.ts'

interface StatusDotProps {
  label: string
  tone: Tone
  /** 속이 빈 원 (VLM 판정 중) */
  hollow?: boolean
  /**
   * 출동(DISPATCHED): 흰 점 + ivory 보통 글자. W-02 표에서만 tone(red) 대신 이 규칙을 쓴다
   * (eventDisplay.ts의 tone 매핑은 W-01·W-03 칩과 같이 쓰므로 그대로 둔다)
   */
  dispatched?: boolean
  /** 셀 안 위치. left면 셀 왼쪽에 붙여 열 이름 시작과 점 시작을 맞춘다 */
  align?: ColumnAlign
}

/** 점 색과 글자 색. 매핑에 값이 늘어도 tone만 맞으면 같은 규칙으로 그린다 */
const DOT_CLASS: Record<Tone, string> = {
  red: 'bg-red',
  amber: 'bg-amber',
  green: 'bg-green',
  ivory: 'bg-ivory',
  gray: 'bg-faint',
}

const TEXT_CLASS: Record<Tone, string> = {
  red: 'text-type-alert',
  amber: 'font-bold text-ivory',
  green: 'text-green',
  ivory: 'text-ivory',
  gray: 'text-mute',
}

// W-02 표의 관제 판단 칸: 점 + 글자 (화면설계서 4.3 매핑). 다른 화면은 StatusChip을 쓴다
// 고정 폭 상자 안은 왼쪽 정렬해 행마다 점이 세로로 맞게 한다. 상자는 align에 따라 셀 왼쪽 또는 가운데
function StatusDot({
  label,
  tone,
  hollow = false,
  dispatched = false,
  align = 'center',
}: StatusDotProps) {
  const place = align === 'left' ? 'justify-self-start' : 'justify-self-center'
  if (label === '—') {
    return <span className={`${place} text-faint`}>—</span>
  }
  const dotClass = hollow
    ? 'border-[1.5px] border-faint'
    : dispatched
      ? 'bg-ivory'
      : DOT_CLASS[tone]
  const textClass = hollow ? 'text-mute' : dispatched ? 'text-ivory' : TEXT_CLASS[tone]

  return (
    <span className={`flex w-[104px] min-w-0 items-center gap-2 ${place}`}>
      <span
        aria-hidden
        className={`size-2 shrink-0 rounded-full ${dotClass}`}
      />
      <span
        className={`truncate ${textClass}`}
        title={label}
      >
        {label}
      </span>
    </span>
  )
}

export default StatusDot
