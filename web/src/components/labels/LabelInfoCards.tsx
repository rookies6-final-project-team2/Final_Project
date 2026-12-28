import type { UseQueryResult } from '@tanstack/react-query'
import { typeLabel } from '../../lib/eventDisplay.ts'
import { reviewCardState } from '../../lib/eventDetailDisplay.ts'
import { formatKst, formatKstTime } from '../../lib/time.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import VlmVerdictPanel from '../dashboard/VlmVerdictPanel.tsx'
import { DetailCard, type InfoRow } from '../detail/DetailCard.tsx'
import StatusChip from '../StatusChip.tsx'

interface LabelInfoCardsProps {
  query: UseQueryResult<EventDetail>
  detail: EventDetail
  /** R-01 rois[].name. 찾지 못하거나 이름이 없으면 roi_id */
  roiName: string
}

// 정보 카드 3개 (화면설계서 W-05 #5): 이벤트(발생, 카메라, 종류·ROI) / VLM 판정(칩, 요약, 설명) / 관제 판단(결정)
// 신뢰도는 표시하지 않는다(화면설계서 3.1, 12/10 결정. Figma의 "신뢰도"·VLM 점수는 쓰지 않음)
// 세 카드가 가운데 열을 나눠 써서 좁다(1280px에서 약 190px). 이름 칸을 W-03(96px)보다 좁게 쓴다
// 관제 판단은 읽기만 한다. 출동·출동 안 함 버튼이 있는 W-03 카드(ReviewDecisionCard)는 쓰지 않는다
function CompactRows({ rows }: { rows: InfoRow[] }) {
  return (
    <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-2 text-[13px] leading-[18px]">
      {rows.map((row) => (
        <div key={row.label} className="contents">
          <dt className="whitespace-nowrap text-faint">{row.label}</dt>
          <dd className={`break-keep tabular-nums ${row.muted ? 'text-mute' : 'text-ivory'}`}>{row.value}</dd>
        </div>
      ))}
    </dl>
  )
}

function LabelInfoCards({ query, detail, roiName }: LabelInfoCardsProps) {
  const review = reviewCardState(detail.review, detail.dispatch)

  return (
    <div className="grid grid-cols-3 items-stretch gap-4">
      <DetailCard titleId="label-event-title" title="이벤트">
        <CompactRows
          rows={[
            { label: '발생', value: formatKst(detail.started_at) },
            { label: '카메라', value: detail.camera_name ?? detail.camera_id },
            { label: '종류 · ROI', value: `${typeLabel(detail.type)} · ${roiName}` },
          ]}
        />
      </DetailCard>

      <div className="rounded-xl border border-line2 bg-panel px-[18px] py-4">
        <VlmVerdictPanel query={query} heading="h2" />
      </div>

      <DetailCard
        titleId="label-review-title"
        title="관제 판단"
        badge={<StatusChip label={review.chip.label} tone={review.chip.tone} />}
      >
        {review.kind === 'waiting' ? (
          // TODO(임시 문구, #193): 1차 대기열에는 판단 대기 이벤트도 섞인다(12/17 결정). 이때 문구는 화면설계서에 없다
          <p className="text-[13px] text-mute">아직 관제 판단 전입니다.</p>
        ) : (
          review.kind !== 'unknown' && (
            <CompactRows
              rows={[
                {
                  label: '결정',
                  value: `${detail.review.reviewed_by ?? '—'} · ${formatKstTime(detail.review.reviewed_at)}`,
                },
              ]}
            />
          )
        )}
      </DetailCard>
    </div>
  )
}

export default LabelInfoCards
