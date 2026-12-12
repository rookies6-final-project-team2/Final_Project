import type { UseQueryResult } from '@tanstack/react-query'
import { ApiError } from '../../api/client.ts'
import { vlmVerdict } from '../../lib/vlmVerdict.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import StatusChip from '../StatusChip.tsx'

interface VlmVerdictPanelProps {
  /** E-02 조회 결과 (useEventDetail) */
  query: UseQueryResult<EventDetail>
}

// VLM 판정 (화면설계서 W-01 #15, Figma 디자인 v0.3). 판정 칩, 출동 권고, 요약 문장
// 표시 규칙은 lib/vlmVerdict.ts
function VlmVerdictPanel({ query }: VlmVerdictPanelProps) {
  return (
    <section aria-labelledby="vlm-verdict-title" className="flex flex-col gap-3">
      <h3 id="vlm-verdict-title" className="text-sm font-bold text-ivory">
        VLM 판정
      </h3>
      <VerdictBody query={query} />
    </section>
  )
}

function VerdictBody({ query }: VlmVerdictPanelProps) {
  if (query.data != null) {
    const verdict = vlmVerdict(query.data)
    return (
      <>
        <div className="flex flex-wrap items-center gap-1.5">
          {verdict.chips.map((chip) => (
            <StatusChip key={chip.label} label={chip.label} tone={chip.tone} />
          ))}
          {verdict.dispatchNeeded && <span className="ml-1 text-xs font-bold text-red">출동 권고</span>}
        </div>
        <div className="flex flex-col gap-1">
          {verdict.summaryTitle && <p className="text-xs text-mute">{verdict.summaryTitle}</p>}
          <p className={`text-sm leading-relaxed ${verdict.summary.muted ? 'text-mute' : 'text-ivory'}`}>
            {verdict.summary.text}
          </p>
        </div>
      </>
    )
  }

  if (query.isPending) return <p className="text-sm text-mute">불러오는 중입니다.</p>

  if (query.error instanceof ApiError && query.error.status === 404) {
    return <p className="text-sm text-mute">해당 이벤트가 없습니다.</p>
  }

  return (
    <div className="flex flex-col items-start gap-2">
      <p className="text-sm text-mute">VLM 판정을 불러오지 못했습니다.</p>
      <button
        type="button"
        onClick={() => void query.refetch()}
        className="h-8 rounded-full border border-line2 px-4 text-xs font-bold text-ivory hover:bg-line"
      >
        다시 시도
      </button>
    </div>
  )
}

export default VlmVerdictPanel
