interface DispatchActionsProps {
  /** 체크한 이벤트 수. 0이면 두 버튼을 막는다 */
  checkedCount: number
  onReject?: () => void
  onDispatch?: () => void
}

// 출동 여부 (화면설계서 W-01 #16, Figma 디자인 v0.3). 체크한 이벤트 전체에 적용한다
// 두 버튼 모두 확인 팝업(ReviewConfirmDialog)을 연다. 팝업은 SelectedEventView가 띄운다
// 배치: 제목 → 32 → "✓ 선택한 이벤트 n건" → 28 → 버튼(48px) → 36 → 자동 배치 안내. 오른쪽 열이 낮으면(side-short) 모두 12px
// TODO(팀 확인, #85): Figma와 순서(Figma는 제목 → 버튼 → 자동 배치 안내 → ✓ n건)와 버튼 높이(Figma 44px)가 다름
function DispatchActions({ checkedCount, onReject, onDispatch }: DispatchActionsProps) {
  const disabled = checkedCount === 0

  return (
    <section aria-labelledby="dispatch-title" className="flex flex-col">
      <h3 id="dispatch-title" className="text-sm font-bold text-ivory">
        출동 여부
      </h3>
      <p className="mt-8 text-xs font-medium text-ivory side-short:mt-3">
        ✓ 선택한 이벤트 {checkedCount}건을 {checkedCount === 1 ? '처리합니다.' : '함께 처리합니다.'}
      </p>
      <div className="mt-7 grid grid-cols-2 gap-2 side-short:mt-3">
        <button
          type="button"
          disabled={disabled}
          onClick={onReject}
          className="h-12 rounded-full border border-line2 text-sm font-bold text-ivory hover:bg-line disabled:cursor-not-allowed disabled:opacity-40"
        >
          출동 안 함
        </button>
        <button
          type="button"
          disabled={disabled}
          onClick={onDispatch}
          className="h-12 rounded-full bg-red-fill text-sm font-bold text-ivory hover:bg-red-fill/85 disabled:cursor-not-allowed disabled:opacity-40"
        >
          출동
        </button>
      </div>
      <p className="mt-9 text-xs text-faint side-short:mt-3">출동 시 출동 요원 1명이 자동 배치됩니다.</p>
    </section>
  )
}

export default DispatchActions
