import { useState } from 'react'
import type { ReviewKind } from '../../hooks/useReviewDecision.ts'
import type { ReviewTarget } from '../../lib/reviewTargets.ts'
import { dispatchStatusDisplay } from '../../lib/eventDisplay.ts'
import { reviewCardState, shortId } from '../../lib/eventDetailDisplay.ts'
import { formatKstTime } from '../../lib/time.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import ReviewConfirmDialog from '../review/ReviewConfirmDialog.tsx'
import StatusChip from '../StatusChip.tsx'
import { DetailCard, InfoRows, type InfoRow } from './DetailCard.tsx'

interface ReviewDecisionCardProps {
  detail: EventDetail
}

/** 화면설계서 7장 "관제 판단 완료" */
const LOCKED_NOTE = '판단 완료 후에는 변경할 수 없습니다.'

// 관제 판단 (화면설계서 W-03 #8 · "관제 판단 상태" 표, Figma 디자인 v0.3 "W-03_이벤트상세_판단대기·출동안함·출동중·처리완료")
// - 판단 대기: [출동 안 함] · [출동] → W-01과 같은 확인 팝업(D-02 / D-01, 이 이벤트 1건)
//   처리하면 useReviewDecision이 이 이벤트의 E-02를 다시 불러와 카드가 판단 완료 상태로 바뀐다
// - 출동 안 함: 결정자·시각
// - 출동 중 / 처리 완료: 결정자·시각, 출동 ID·요원·단계(처리 완료면 처리 완료 시각)
// 결정자(reviewed_by)·요원(assignee)은 받은 문자열을 그대로 쓴다
// TODO(팀 확인, #164): reviewed_by·assignee가 ID인지 이름인지 API 설계서에 없다
function ReviewDecisionCard({ detail }: ReviewDecisionCardProps) {
  // 팝업을 연 순간의 대상. 처리 중 E-02가 다시 불러와져도 이 값으로 보낸다
  const [dialog, setDialog] = useState<{ kind: ReviewKind; targets: ReviewTarget[] } | null>(null)
  const open = (kind: ReviewKind) => setDialog({ kind, targets: [detail] })
  const state = reviewCardState(detail.review, detail.dispatch)
  const { review, dispatch } = detail

  const decidedRow: InfoRow = {
    label: '결정',
    value: `${review.reviewed_by ?? '—'} · ${formatKstTime(review.reviewed_at)}`,
  }
  const dispatchRow: InfoRow | null =
    dispatch == null
      ? null
      : {
          label: '출동',
          // 출동 ID는 축약하고 전체 ID는 title로 (dispatch_id는 UUID v4, API 설계서 2.1)
          value: (
            <>
              <span title={dispatch.dispatch_id}>{shortId(dispatch.dispatch_id)}</span>
              {' · '}
              {state.kind === 'completed'
                ? `${formatKstTime(dispatch.completed_at)} 처리 완료`
                : [dispatch.assignee, dispatchStatusDisplay(dispatch.status).label]
                    .filter((v) => v != null)
                    .join(' · ')}
            </>
          ),
        }

  return (
    <DetailCard
      titleId="review-decision-title"
      title="관제 판단"
      badge={<StatusChip label={state.chip.label} tone={state.chip.tone} />}
      dense
    >
      {state.kind === 'waiting' ? (
        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => open('reject')}
            className="h-11 rounded-full border border-line2 text-sm font-bold text-ivory hover:bg-line"
          >
            출동 안 함
          </button>
          <button
            type="button"
            onClick={() => open('dispatch')}
            className="h-11 rounded-full bg-red-fill text-sm font-bold text-ivory hover:bg-red-fill/85"
          >
            출동
          </button>
        </div>
      ) : (
        state.kind !== 'unknown' && (
          <div className="flex flex-col gap-3">
            <InfoRows rows={dispatchRow ? [decidedRow, dispatchRow] : [decidedRow]} />
            <p className="text-xs text-faint">{LOCKED_NOTE}</p>
          </div>
        )
      )}

      {dialog && (
        <ReviewConfirmDialog kind={dialog.kind} targets={dialog.targets} onClose={() => setDialog(null)} />
      )}
    </DetailCard>
  )
}

export default ReviewDecisionCard
