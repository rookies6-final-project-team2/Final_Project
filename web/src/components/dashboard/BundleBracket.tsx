import type { ReactNode } from 'react'

interface BundleBracketProps {
  /** 묶음 건수 (화면에는 보이지 않고 aria-label로만 전달) */
  count: number
  cameraId: string
  children: ReactNode
}

// 같은 카메라 동시 발생 묶음 (화면설계서 3.4, 디자인은 W-02 왼쪽 대괄호 방식)
// 카드 밖 왼쪽 여백에 세로선 하나를 첫 카드 가운데부터 마지막 카드 가운데까지 그리고,
// 카드마다 그리는 가로 틱(EventCard inBundle)과 합쳐 ┌ ├ └ 모양을 만든다
// 선 굵기 1px, 반투명 ivory(50%) (W-02 표는 2px ivory). 대시보드 카드 목록에서는 가볍게 보이도록 얇고 연하게 둔다
// 세로선 top 36px = 첫 카드 높이 72px의 가운데(틱 윗변), bottom 35px = 마지막 카드 틱 아랫변(37px)까지
// 정수 px에 두어 배율 100%에서도 흐려지지 않게 한다
function BundleBracket({ count, cameraId, children }: BundleBracketProps) {
  return (
    <div
      role="group"
      aria-label={`동시 발생 ${count}건 · ${cameraId}`}
      className="relative flex flex-col gap-2"
    >
      <span
        aria-hidden
        className="pointer-events-none absolute top-[36px] bottom-[35px] left-0 w-px bg-ivory/50"
      />
      {children}
    </div>
  )
}

export default BundleBracket
