import type { UseQueryResult } from '@tanstack/react-query'
import { useState } from 'react'
import { cameraModeLabel } from '../../lib/eventDetailDisplay.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import SnapshotView from '../dashboard/SnapshotView.tsx'
import EventClipPlayer from '../detail/EventClipPlayer.tsx'

interface LabelVideoPanelProps {
  /** E-02 조회 결과. data가 있을 때만 그린다 */
  query: UseQueryResult<EventDetail>
  detail: EventDetail
}

/**
 * 영상 높이: 1440×900에서 아래 정보 카드까지 첫 화면에 들어오도록 위아래 요소 높이를 빼고 줄인다
 *   영상 위(헤더 60 + 본문 여백 24 + 제목 줄·필터 약 90 + 간격 16 + 패널 안쪽·제목 줄 약 60 ≈ 250)
 *   + 영상 아래(시간축·컨트롤 약 100 + 간격 16 + 정보 카드 약 150 + 아래 여백 24 ≈ 290)
 */
const RESERVED_HEIGHT = 540

// 영상 (화면설계서 W-05 #4): 녹화 영상, 이벤트 대상 1명의 bbox, [재생]·진행 막대, [근거 스냅샷 보기]
// 녹화 영상은 W-03 부품을 그대로 쓴다(E-02 clip.url 우선, 없으면 E-04 / E-03 대상 bbox)
// W-05는 탐지 박스를 항상 그리고 감시 구역(ROI)은 그리지 않는다. "탐지 박스"·"ROI 표시" 토글도 두지 않는다(12/17 팀 결정)
// [근거 스냅샷 보기]를 누르면 같은 자리에 W-01 근거 스냅샷(E-02 snapshot·bbox)을 보이고, 다시 누르면 녹화 영상으로 돌아간다
// 항목이 바뀌면 감싼 쪽이 key로 새로 만들어 녹화 영상으로 돌아간다
function LabelVideoPanel({ query, detail }: LabelVideoPanelProps) {
  const [showSnapshot, setShowSnapshot] = useState(false)

  return (
    <section aria-label="녹화 영상" className="flex flex-col gap-3 rounded-xl border border-line2 bg-panel p-3.5">
      <div className="flex items-center gap-3">
        <p className="min-w-0 truncate text-[13px] text-mute">
          {showSnapshot ? '근거 스냅샷' : '녹화 영상'} · {detail.camera_name ?? detail.camera_id} ·{' '}
          {cameraModeLabel(detail.is_ir)}
        </p>
        <button
          type="button"
          aria-pressed={showSnapshot}
          onClick={() => setShowSnapshot((v) => !v)}
          className="ml-auto h-8 shrink-0 rounded-full border border-line2 px-3.5 text-xs font-bold text-ivory hover:bg-line"
        >
          {showSnapshot ? '녹화 영상 보기' : '근거 스냅샷 보기'}
        </button>
      </div>
      {showSnapshot ? (
        <SnapshotView query={query} />
      ) : (
        <EventClipPlayer
          detail={detail}
          refetch={query.refetch}
          roi={null}
          reservedHeight={RESERVED_HEIGHT}
          showOverlayToggles={false}
        />
      )}
    </section>
  )
}

export default LabelVideoPanel
