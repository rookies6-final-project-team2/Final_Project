import { useQueries } from '@tanstack/react-query'
import { Fragment } from 'react'
import { Link } from 'react-router'
import { eventDetailQuery } from '../../hooks/useEventDetail.ts'
import { dispatchStatusDisplay } from '../../lib/eventDisplay.ts'
import { appearanceText, assigneeLabel, dispatchSteps, shortId, type DispatchStep } from '../../lib/eventDetailDisplay.ts'
import { formatKstTime } from '../../lib/time.ts'
import type { EventDetail, EventDispatch } from '../../types/eventDetail.ts'
import StatusChip from '../StatusChip.tsx'
import { DetailCard, InfoRows } from './DetailCard.tsx'

interface DispatchInfoCardProps {
  detail: EventDetail
  dispatch: EventDispatch
}

// 출동 정보 (화면설계서 W-03 #9 · "관제 판단 상태" 표, Figma 디자인 v0.3 "W-03_이벤트상세_출동중·처리완료")
// 출동 확정 후에만 표시. 단계(확정 · 배치 · 발송 · 처리 완료), 출동 ID, 요원, 발송·처리 완료 시각, 묶인 이벤트, 인상착의
// 출동 SSE(dispatch.*) 실시간 갱신은 범위 밖. S-01 event.updated로 E-02를 다시 불러올 때 함께 바뀐다
function DispatchInfoCard({ detail, dispatch }: DispatchInfoCardProps) {
  const status = dispatchStatusDisplay(dispatch.status)
  const steps = dispatchSteps(detail.review, dispatch)
  const appearance = appearanceText(detail.appearance, dispatch.appearance_status)
  const assignee = assigneeLabel(dispatch)

  return (
    <DetailCard
      titleId="dispatch-info-title"
      title="출동 정보"
      badge={<StatusChip label={status.label} tone={status.tone} />}
      dense
    >
      <DispatchStepper steps={steps} />
      <InfoRows
        rows={[
          { label: '출동 ID', value: <span title={dispatch.dispatch_id}>{shortId(dispatch.dispatch_id)}</span> },
          { label: '출동 요원', value: assignee.text, muted: assignee.muted },
          { label: '발송', value: formatKstTime(dispatch.sent_at), muted: dispatch.sent_at == null },
          {
            label: '처리 완료',
            // Figma 디자인 v0.3 "W-03_이벤트상세_처리완료" 문구 (출동 요원 앱의 완료 보고, API 설계서 D-04)
            value: dispatch.completed_at == null ? '—' : `${formatKstTime(dispatch.completed_at)} · 출동 요원 보고`,
            muted: dispatch.completed_at == null,
          },
          { label: '묶인 이벤트', value: <BundledEvents currentId={detail.event_id} eventIds={dispatch.event_ids} /> },
          { label: '인상착의', value: appearance.text, muted: appearance.muted },
        ]}
      />
    </DetailCard>
  )
}

/** 단계 표시: 완료는 초록 ✓, 나머지는 회색 빈 원. 단계 사이 선은 다음 단계가 끝났으면 초록 */
function DispatchStepper({ steps }: { steps: DispatchStep[] }) {
  return (
    <ol className="flex items-center gap-2">
      {steps.map((step, i) => (
        <Fragment key={step.label}>
          {i > 0 && (
            <li aria-hidden className={`h-px min-w-3 flex-1 ${step.done ? 'bg-green/50' : 'bg-line2'}`} />
          )}
          <li className="flex shrink-0 items-center gap-1.5" title={step.at != null ? formatKstTime(step.at) : undefined}>
            <span
              aria-hidden
              className={`flex size-4 items-center justify-center rounded-full border text-[10px] leading-none ${
                step.done ? 'border-green/60 bg-green/10 text-green' : 'border-line2 text-transparent'
              }`}
            >
              ✓
            </span>
            <span className={`text-xs font-bold ${step.done ? 'text-green' : 'text-mute'}`}>
              {step.label}
              <span className="sr-only">{step.done ? ' 완료' : ' 대기'}</span>
            </span>
          </li>
        </Fragment>
      ))}
    </ol>
  )
}

/**
 * 같은 출동에 묶인 이벤트 (dispatch.event_ids). 각 이벤트의 발생 시각을 E-02로 읽어 시각순으로 잇는다
 * Figma 예시 "23:43:36 · 23:43:37 (묶음 2건)". 다른 이벤트는 그 상세로 가는 링크, 읽기 전에는 ID 축약
 * TODO(팀 확인, #164): 현재 이벤트를 목록에 넣을지 문서에 없다. 넣고 굵게 표시
 */
function BundledEvents({ currentId, eventIds }: { currentId: string; eventIds: string[] }) {
  const results = useQueries({ queries: eventIds.map((id) => eventDetailQuery(id)) })
  const items = eventIds
    .map((id, i) => ({ id, startedAt: results[i]?.data?.started_at ?? null }))
    .sort((a, b) => (a.startedAt ?? Infinity) - (b.startedAt ?? Infinity))

  return (
    <span>
      {items.map((item, i) => {
        const text = item.startedAt != null ? formatKstTime(item.startedAt) : shortId(item.id)
        return (
          <Fragment key={item.id}>
            {i > 0 && ' · '}
            {item.id === currentId ? (
              <span className="font-bold">{text}</span>
            ) : (
              <Link to={`/events/${item.id}`} className="underline decoration-line2 underline-offset-2 hover:decoration-ivory">
                {text}
              </Link>
            )}
          </Fragment>
        )
      })}
      {items.length > 1 && ` (묶음 ${items.length}건)`}
    </span>
  )
}

export default DispatchInfoCard
