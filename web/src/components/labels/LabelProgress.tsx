interface LabelProgressProps {
  /** 대기열을 받은 시점의 미입력 건수 (E-01 total_count) */
  total: number
  /** 지금 보는 항목 위치(0부터). 다 돌았으면 null */
  currentIndex: number | null
  /** 이 화면에서 저장한 건수 */
  saved: number
  /** 서버에 아직 받지 않은 이벤트가 있음 ([더 불러오기]) */
  hasMore: boolean
}

// 진행률 (화면설계서 W-05 #1, Figma "W-05_라벨 검토"): "미입력 n건 중 k번째", 입력 건수, 진행 막대
// 막대는 저장한 건수 / n. "입력 n"은 막대와 함께 여기에만 둔다(대기열 머리줄에는 두지 않음, 12/17 팀 의견)
// TODO(임시 문구, #193): 모두 입력한 뒤의 진행률 문구는 화면설계서에 없다
// 받은 항목을 모두 입력했지만 남은 이벤트가 있으면 "모두 입력" 대신 "미입력 n건"만 보인다
function LabelProgress({ total, currentIndex, saved, hasMore }: LabelProgressProps) {
  const ratio = total > 0 ? Math.min(1, saved / total) : 0
  let title = `미입력 ${total}건 중 ${(currentIndex ?? 0) + 1}번째`
  if (currentIndex == null) title = hasMore ? `미입력 ${total}건` : `미입력 ${total}건 모두 입력`

  return (
    // 필터 줄 오른쪽 끝(ml-auto). 줄바꿈 판단은 240px 기준이라 그만큼 남으면 같은 줄에 남고,
    // 남는 자리만큼 clamp(280px, 24vw, 360px)까지 늘어난다(자리가 모자라면 막대가 240px까지 줄어든 모양)
    <div className="ml-auto flex max-w-[clamp(280px,24vw,360px)] flex-[1_1_240px] flex-col gap-2">
      <div className="flex items-baseline justify-between gap-3 text-[13px] whitespace-nowrap">
        <span className="font-bold text-ivory tabular-nums">{title}</span>
        <span className="text-mute tabular-nums">입력 {saved}</span>
      </div>
      <div
        role="progressbar"
        aria-label="라벨 검토 진행률"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={saved}
        className="h-1 overflow-hidden rounded-full bg-line2"
      >
        <div style={{ width: `${ratio * 100}%` }} className="h-full rounded-full bg-ivory transition-[width]" />
      </div>
    </div>
  )
}

export default LabelProgress
