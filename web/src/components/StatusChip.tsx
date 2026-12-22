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
  /** 빨강 채움 강조 (예: 출동 권고 "필요") */
  filled?: boolean
  /** 열마다 같은 고정 폭으로 맞출 때 (W-01·W-02 공통) */
  width?: ChipWidth
}

// 상태 칩 (화면설계서 4.3). 칩 글자 12, 높이 22
function StatusChip({ label, tone, filled = false, width = 'auto' }: StatusChipProps) {
  const color = filled ? 'border-red-fill bg-red-fill text-ivory' : toneChipClass[tone]
  const fixed = width !== 'auto'
  return (
    <span
      title={fixed ? label : undefined}
      className={`${chipBaseClass} ${chipWidthClass[width]} ${color}`}
    >
      {fixed ? <span className="truncate">{label}</span> : label}
    </span>
  )
}

export default StatusChip
