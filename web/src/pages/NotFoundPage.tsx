import { Link } from 'react-router'

/**
 * 없는 주소로 들어왔을 때. 공통 헤더 아래 본문에 안내와 [대시보드]를 둔다 (W-03 이벤트 없음과 같은 모양)
 * TODO(임시 문구, #263): 없는 주소 안내는 화면설계서 6장에 없다
 */
function NotFoundPage() {
  return (
    <div className="flex min-h-[360px] flex-col items-center justify-center gap-4 rounded-xl border border-line2 bg-panel px-6 text-center">
      <h1 className="text-sm text-ivory">페이지를 찾을 수 없습니다.</h1>
      <Link
        to="/"
        className="inline-flex h-9 items-center rounded-full border border-line2 px-5 text-sm font-bold text-ivory hover:bg-line"
      >
        대시보드
      </Link>
    </div>
  )
}

export default NotFoundPage
