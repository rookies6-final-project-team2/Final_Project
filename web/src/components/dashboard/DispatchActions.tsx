interface DispatchActionsProps {
  /** 체크한 이벤트 수. 0이면 두 버튼을 막는다 */
  checkedCount: number
  onReject?: () => void
  onDispatch?: () => void
}

// 출동 여부 (화면설계서 W-01 #16, Figma 디자인 v0.3). 체크한 이벤트 전체에 적용한다
// TODO(#85): [출동 안 함]·[출동] 확인 팝업(D-01·D-02)은 다음 작업에서 연결
function DispatchActions({ checkedCount, onReject, onDispatch }: DispatchActionsProps) {
  const disabled = checkedCount === 0

  return (
    <section aria-labelledby="dispatch-title" className="flex flex-col gap-3">
      <h3 id="dispatch-title" className="text-sm font-bold text-ivory">
        출동 여부
      </h3>
      <div className="grid grid-cols-2 gap-2">
        <button
          type="button"
          disabled={disabled}
          onClick={onReject}
          className="h-10 rounded-full border border-line2 text-sm font-bold text-ivory hover:bg-line disabled:cursor-not-allowed disabled:opacity-40"
        >
          출동 안 함
        </button>
        <button
          type="button"
          disabled={disabled}
          onClick={onDispatch}
          className="h-10 rounded-full bg-red text-sm font-bold text-ivory hover:bg-red/85 disabled:cursor-not-allowed disabled:opacity-40"
        >
          출동
        </button>
      </div>
      <p className="text-xs text-mute">출동 시 출동 요원 1명이 자동 배치됩니다.</p>
      <p className="text-xs text-ivory">✓ 선택한 이벤트 {checkedCount}건을 함께 처리합니다.</p>
    </section>
  )
}

export default DispatchActions
