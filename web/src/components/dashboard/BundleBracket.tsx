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
// 세로선 top·bottom 35px = 카드 높이 72px의 가운데(36px) - 선 굵기 절반(1px)
function BundleBracket({ count, cameraId, children }: BundleBracketProps) {
  return (
    <div
      role="group"
      aria-label={`동시 발생 ${count}건 · ${cameraId}`}
      className="relative flex flex-col gap-2"
    >
      <span
        aria-hidden
        className="pointer-events-none absolute top-[35px] bottom-[35px] left-0.5 w-[2px] bg-ivory"
      />
      {children}
    </div>
  )
}

export default BundleBracket
