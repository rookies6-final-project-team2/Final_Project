import type { KeyboardEvent } from 'react'
import { useNavigate } from 'react-router'
import {
  dispatchRecommendation,
  priorityGroupDisplay,
  reviewCellDisplay,
  summaryText,
  typeLabel,
  typeTextClass,
  vlmPhase,
} from '../../lib/eventDisplay.ts'
import { formatKst } from '../../lib/time.ts'
import type { EventListItem } from '../../types/event.ts'
import { SUMMARY_PAD, columnAlign, eventGridCols } from './eventColumns.ts'
import StatusDot from './StatusDot.tsx'

interface EventRowProps {
  item: EventListItem
  /**
   * priority=LOW 행의 요약 앞에 amber "오탐 의심" 글자 (판단 완료 탭)
   * LOW는 즉시 판정 NOT_PERSON 또는 구간 판정 오탐일 때다 (API 설계서 2.4 Priority)
   */
  markLowPriority?: boolean
  /** 같은 카메라 동시 발생 묶음에 속한 행이면 묶음 안 위치 */
  bundle?: RowBundle
}

export interface RowBundle {
  first: boolean
  last: boolean
  /** 묶음 첫 행이 목록 맨 위 행인지 */
  atTop: boolean
}

const dash = <span className="text-center text-faint">—</span>

// 이벤트 표 한 행. 클릭·Enter로 W-03 이동 (화면설계서 W-02 #4·#6·#12)
// 그룹과 관계없이 같은 글자색으로 그린다 (그룹은 제목 줄 색 네모로만 구분)
function EventRow({ item, markLowPriority = false, bundle }: EventRowProps) {
  const navigate = useNavigate()
  const recommendation = dispatchRecommendation(item)
  const summary = summaryText(item)
  const review = reviewCellDisplay(item)
  const reviewPending =
    item.review_status === 'WAITING' && vlmPhase(item) === 'pending'

  const openDetail = () => navigate(`/events/${item.event_id}`)

  const onRowKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Enter') openDetail()
  }

  // 목록 맨 위 행만 위 구분선 없음. 묶음 행은 묶음 래퍼 div 안에 있어 first: 대신 atTop으로 판단
  const topBorderClass = bundle
    ? bundle.first && bundle.atTop
      ? 'border-t-0'
      : ''
    : 'first:border-t-0'

  // 묶음 대괄호 세로선 (2px): 첫 행 ┌ (가운데→아래), 가운데 행 ├ (위→아래), 마지막 행 └ (위→가운데)
  // 기준은 발생 시각 글자 상자의 세로 가운데 = 행 가운데. 행(40px)의 위·아래 끝까지 약 20px이고,
  // 1~2px 더 길게 그려 이웃 묶음 행의 선과 겹치게 해서 행 사이 구분선에서 끊기지 않게 한다
  const bracketVerticalClass = bundle
    ? bundle.first
      ? 'top-[calc(50%-1px)] h-[22px]'
      : bundle.last
        ? 'top-[calc(50%-22px)] h-[23px]'
        : 'top-[calc(50%-22px)] h-[44px]'
    : ''

  return (
    <div
      role="link"
      tabIndex={0}
      onClick={openDetail}
      onKeyDown={onRowKeyDown}
      className={`${eventGridCols} h-10 cursor-pointer border-t border-line/60 text-sm whitespace-nowrap text-ivory hover:bg-line focus-visible:bg-line focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ivory ${topBorderClass} ${
        recommendation === 'needed'
          ? 'shadow-[inset_2px_0_0_var(--color-red)]'
          : ''
      }`}
    >
      {/* 발생 시각. 동시 발생 묶음 행이면 글자 왼쪽에 대괄호를 붙인다
          가로선 8px, 가로선 끝과 글자 사이 10px. 글자 폭이 행마다 같아(tabular 숫자) 세로선도 같은 x에 놓인다
          각 행이 자기 조각만 그려 상자 스크롤로 일부가 가려져도 보이는 행의 선은 이어진다
          행에는 position을 주지 않는다: 아래 행 배경(hover)이 겹쳐 그린 선을 덮지 않게 */}
      <span className="text-center">
        <span className="relative inline-block">
          {formatKst(item.started_at)}
          {bundle && (
            <>
              <span
                aria-hidden
                className={`pointer-events-none absolute right-[calc(100%+16px)] w-[2px] bg-ivory ${bracketVerticalClass}`}
              />
              <span
                aria-hidden
                className="pointer-events-none absolute top-[calc(50%-1px)] right-[calc(100%+10px)] h-[2px] w-2 bg-ivory"
              />
            </>
          )}
        </span>
      </span>

      <span className={`truncate text-center ${typeTextClass(item)}`}>
        {typeLabel(item.type)}
      </span>

      <span className="truncate text-center">{item.camera_name ?? item.camera_id}</span>

      <StatusDot
        label={review.label}
        tone={review.tone}
        hollow={reviewPending}
        dispatched={item.review_status === 'DISPATCHED'}
        align={columnAlign('review')}
      />

      {recommendation === 'needed' ? (
        <span className="text-center font-bold text-type-alert">필요</span>
      ) : recommendation === 'not_needed' ? (
        <span className="text-center text-mute">불필요</span>
      ) : (
        dash
      )}

      <span className={`flex min-w-0 items-center gap-2 ${SUMMARY_PAD}`}>
        {markLowPriority && item.priority === 'LOW' && (
          <span className="shrink-0 text-xs font-semibold text-amber">
            {priorityGroupDisplay('LOW').label}
          </span>
        )}
        <span
          className={`truncate ${summary.muted ? 'text-mute' : ''}`}
          title={summary.text}
        >
          {summary.text}
        </span>
      </span>

      <span
        className={`text-center ${item.reviewed_at == null ? 'text-faint' : ''}`}
      >
        {formatKst(item.reviewed_at)}
      </span>
    </div>
  )
}

export default EventRow
