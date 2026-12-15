import type { ReactNode } from 'react'

interface LivePanelProps {
  /** 화면 읽기 프로그램용 패널 이름 */
  label: string
  /**
   * 머리줄(높이 44px, 아래 구분선) 안에 넣을 내용. 없으면 머리줄을 그리지 않는다
   * 선택 없음 상태는 "실시간 영상 · 전체 카메라", 이벤트 선택 상태는 선택한 이벤트 정보 줄을 넣는다
   */
  header?: ReactNode
  children: ReactNode
}

// 대시보드 왼쪽 영상 패널 상자. 오른쪽 처리할 이벤트 패널과 같은 모양(둥근 모서리, panel 배경, 테두리)
// 선택 없음(CameraGrid)과 이벤트 선택(SelectedEventView) 두 상태가 같이 쓴다
function LivePanel({ label, header, children }: LivePanelProps) {
  return (
    <section
      aria-label={label}
      className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden rounded-lg border border-line2 bg-panel"
    >
      {header != null && (
        <div className="flex h-11 shrink-0 items-center gap-3 border-b border-line px-3">{header}</div>
      )}
      <div className="min-h-0 flex-1 p-3">{children}</div>
    </section>
  )
}

export default LivePanel
