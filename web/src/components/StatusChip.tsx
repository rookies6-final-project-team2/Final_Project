import {
  chipBaseClass,
  chipWidthClass,
  toneChipClass,
  type ChipWidth,
  type Tone,
} from '../lib/eventDisplay.ts'

interface StatusChipProps {
  label: string
  tone: Tone
  /** 열마다 같은 고정 폭으로 맞출 때 (W-01·W-02 공통) */
  width?: ChipWidth
}

// 상태 칩 (화면설계서 4.3). 칩 글자 12, 높이 22
function StatusChip({ label, tone, width = 'auto' }: StatusChipProps) {
  const fixed = width !== 'auto'
  return (
    <span
      title={fixed ? label : undefined}
      className={`${chipBaseClass} ${chipWidthClass[width]} ${toneChipClass[tone]}`}
    >
      {fixed ? <span className="truncate">{label}</span> : label}
    </span>
  )
}

export default StatusChip
