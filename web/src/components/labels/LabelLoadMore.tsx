interface LabelLoadMoreProps {
  loading: boolean
  /** 마지막 [더 불러오기]가 실패함 */
  failed: boolean
  onLoad: () => void
}

const buttonClass =
  'h-8 rounded-full border border-line2 px-4 text-xs font-bold text-ivory hover:bg-line disabled:cursor-default disabled:text-mute disabled:hover:bg-transparent'

// [더 불러오기] (PR #199 리뷰, 12/18): 서버에 남은 미입력 이벤트 다음 500건을 대기열 아래에 이어 받는다
// 대기열 맨 아래와, 받은 항목을 모두 입력했을 때의 안내에 같은 모양으로 둔다
// TODO(임시 문구, #193): [더 불러오기]와 실패 문구는 화면설계서에 없다. 실패는 6장 서버 오류 문구를 쓴다
function LabelLoadMore({ loading, failed, onLoad }: LabelLoadMoreProps) {
  if (failed && !loading) {
    return (
      <div className="flex flex-col items-center gap-2">
        <p className="text-xs text-mute">일시적인 오류가 발생했습니다. 다시 시도하십시오.</p>
        <button type="button" onClick={onLoad} className={buttonClass}>
          다시 시도
        </button>
      </div>
    )
  }
  return (
    <button type="button" onClick={onLoad} disabled={loading} className={buttonClass}>
      {loading ? '불러오는 중…' : '더 불러오기'}
    </button>
  )
}

export default LabelLoadMore
