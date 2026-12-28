import type { UseQueryResult } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { notFoundMessage } from '../../lib/apiErrorMessage.ts'
import { vlmVerdict } from '../../lib/vlmVerdict.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import StatusChip from '../StatusChip.tsx'

interface VlmVerdictPanelProps {
  /** E-02 조회 결과 (useEventDetail) */
  query: UseQueryResult<EventDetail>
  /** 제목 단계. 옆 카드 제목이 h2인 화면(W-03·W-05)은 h2 */
  heading?: 'h2' | 'h3'
}

// VLM 판정 (화면설계서 W-01 #15, Figma 디자인 v0.3). 표시 규칙은 lib/vlmVerdict.ts
// 제목 줄: "VLM 판정" 오른쪽에 판정 칩(즉시 판정 → 구간 판정)과 출동 권고를 이어 붙이고, 넘치면 줄바꿈
// 요약 문장은 본문 14px Regular (Figma 17px Bold와 다름. TODO(팀 확인, #85))
function VlmVerdictPanel({ query, heading: Heading = 'h3' }: VlmVerdictPanelProps) {
  const verdict = query.data != null ? vlmVerdict(query.data) : null

  return (
    <section aria-labelledby="vlm-verdict-title" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
        <Heading id="vlm-verdict-title" className="text-sm font-bold text-ivory">
          VLM 판정
        </Heading>
        {verdict?.chips.map((chip) => <StatusChip key={chip.label} label={chip.label} tone={chip.tone} />)}
        {verdict?.dispatchNeeded && <span className="text-xs font-bold text-red">출동 권고</span>}
      </div>

      {verdict != null ? (
        <div className="flex flex-col gap-1">
          {verdict.summaryTitle && <p className="text-xs text-mute">{verdict.summaryTitle}</p>}
          <p className={`text-sm leading-relaxed ${verdict.summary.muted ? 'text-mute' : 'text-ivory'}`}>
            {verdict.summary.text}
          </p>
        </div>
      ) : (
        <QueryStatus query={query} />
      )}
    </section>
  )
}

/** 조회 중·404·오류 안내 */
function QueryStatus({ query }: VlmVerdictPanelProps): ReactNode {
  if (query.isPending) return <p className="text-sm text-mute">불러오는 중입니다.</p>

  // 404는 다시 시도해도 같으므로 문구만 보인다 (이벤트 없음 / 백엔드 미구현)
  const notFound = notFoundMessage(query.error)
  if (notFound != null) return <p className="text-sm text-mute">{notFound}</p>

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
