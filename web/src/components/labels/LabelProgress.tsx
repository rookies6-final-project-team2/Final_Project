interface LabelProgressProps {
  /** 대기열을 받은 시점의 미입력 건수 (E-01 total_count) */
  total: number
  /** 지금 보는 항목 위치(0부터). 다 돌았으면 null */
  currentIndex: number | null
  /** 이 화면에서 저장한 건수 */
  saved: number
  /** 이 화면에서 건너뛴 건수 */
  skipped: number
}

// 진행률 (화면설계서 W-05 #1, Figma "W-05_라벨 검토"): "미입력 n건 중 k번째", 입력·건너뜀 건수, 진행 막대
// 막대는 처리한 건수(입력 + 건너뜀) / n
// TODO(임시 문구, #193): 모두 확인한 뒤의 진행률 문구는 화면설계서에 없다
function LabelProgress({ total, currentIndex, saved, skipped }: LabelProgressProps) {
  const done = saved + skipped
  const ratio = total > 0 ? Math.min(1, done / total) : 0
  const title = currentIndex == null ? `미입력 ${total}건 모두 확인` : `미입력 ${total}건 중 ${currentIndex + 1}번째`

  return (
    <div className="flex w-[clamp(280px,24vw,360px)] flex-col gap-2">
      <div className="flex items-baseline justify-between gap-3 text-[13px]">
        <span className="font-bold text-ivory tabular-nums">{title}</span>
        <span className="text-mute tabular-nums">
          입력 {saved} · 건너뜀 {skipped}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label="라벨 검토 진행률"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={done}
        className="h-1 overflow-hidden rounded-full bg-line2"
      >
        <div style={{ width: `${ratio * 100}%` }} className="h-full rounded-full bg-ivory transition-[width]" />
      </div>
    </div>
  )
}

export default LabelProgress
