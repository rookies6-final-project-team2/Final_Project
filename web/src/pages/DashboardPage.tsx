import { useState } from 'react'
import CameraGrid, { type CameraLayout } from '../components/dashboard/CameraGrid.tsx'
import PendingEventPanel from '../components/dashboard/PendingEventPanel.tsx'
import type { ListSort } from '../lib/eventListParams.ts'

// W-01 대시보드 (화면설계서 W-01). 왼쪽 실시간 영상, 오른쪽 처리할 이벤트
// 화면 높이에 맞춘다: 헤더 60px + 본문 위아래 여백 48px을 뺀 높이. 폭은 최소 1280px부터 늘어난다
function DashboardPage() {
  const [layout, setLayout] = useState<CameraLayout>('2x2')
  const [sort, setSort] = useState<ListSort>('desc')
  // 체크한 이벤트. TODO(#85): 카드 선택, 묶음 기본 체크, 다른 카메라 함께 체크 금지는 선택 상태 작업에서
  const [checkedIds, setCheckedIds] = useState<ReadonlySet<string>>(() => new Set())

  const toggleCheck = (eventId: string) =>
    setCheckedIds((prev) => {
      const next = new Set(prev)
      if (next.has(eventId)) next.delete(eventId)
      else next.add(eventId)
      return next
    })

  return (
    <div className="flex h-[calc(100dvh-108px)] min-h-[640px] gap-6">
      <h1 className="sr-only">대시보드</h1>
      <CameraGrid layout={layout} onLayoutChange={setLayout} />
      <PendingEventPanel
        sort={sort}
        onSortChange={setSort}
        checkedIds={checkedIds}
        onToggleCheck={toggleCheck}
      />
    </div>
  )
}

export default DashboardPage
