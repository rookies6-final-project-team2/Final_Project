import { typeLabel } from '../../lib/eventDisplay.ts'
import type { ReviewTargetSummary as Summary } from '../../lib/reviewTargets.ts'
import { formatKstTime } from '../../lib/time.ts'
import StatusChip from '../StatusChip.tsx'

interface ReviewTargetSummaryProps {
  summary: Summary
}

// 확인 팝업의 대상 요약 (화면설계서 W-01 #19·#23, Figma 디자인 v0.3 "W-01_대시보드_안A_출동확정")
// 1줄: 유형 칩 · "카메라명 · n건"(자르지 않고 줄바꿈), 2줄: 첫 ~ 마지막 발생 시각(1건이면 시각 하나)
// TODO(임시 규칙, #85): Figma는 한 줄(칩 · 카메라명 · 시각 "·" 구분)이고 칩 1개 예시만 있다.
//   긴 카메라명이 잘리지 않게 두 줄로 나누고, 유형이 여러 개면 칩을 모두 보이며, 시각 범위는 "~"로 잇는다
function ReviewTargetSummary({ summary }: ReviewTargetSummaryProps) {
  const { types, cameraName, count, firstAt, lastAt } = summary
  const time =
    firstAt == null
      ? '—'
      : firstAt === lastAt
        ? formatKstTime(firstAt)
        : `${formatKstTime(firstAt)} ~ ${formatKstTime(lastAt)}`

  return (
    <div className="flex flex-col gap-1.5 rounded-lg border border-line bg-night px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5">
        {types.map((type) => (
          <StatusChip key={type} label={typeLabel(type)} tone="red" filled />
        ))}
        <p className="text-[13px] font-bold leading-4 break-keep text-ivory">
          {cameraName} · {count}건
        </p>
      </div>
      <p className="text-[13px] leading-4 tabular-nums text-mute">{time}</p>
    </div>
  )
}

export default ReviewTargetSummary
