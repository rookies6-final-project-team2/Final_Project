import { useState, type ReactNode } from 'react'
import { ApiError } from '../../api/client.ts'
import { useEventDetail } from '../../hooks/useEventDetail.ts'
import { useLabelShortcuts } from '../../hooks/useLabelShortcuts.ts'
import { useRoiConfig } from '../../hooks/useRoiConfig.ts'
import { saveLabelFailure, useSaveLabel } from '../../hooks/useSaveLabel.ts'
import { notFoundMessage } from '../../lib/apiErrorMessage.ts'
import {
  EMPTY_DRAFT,
  chooseLabel,
  compareWithVlm,
  nextUnhandledIndex,
  toLabelRequest,
  type LabelDraft,
  type QueueOutcome,
} from '../../lib/labelReview.ts'
import type { EventListItem } from '../../types/event.ts'
import type { LabelPutRequest } from '../../types/label.ts'
import LabelInfoCards from './LabelInfoCards.tsx'
import LabelInputPanel from './LabelInputPanel.tsx'
import LabelProgress from './LabelProgress.tsx'
import LabelQueue from './LabelQueue.tsx'
import LabelVideoPanel from './LabelVideoPanel.tsx'

interface LabelWorkspaceProps {
  /** 대기열 (받은 시점에 고정, useLabelQueue) */
  items: EventListItem[]
  /** 받은 시점의 미입력 건수 */
  total: number
  /** 대기열 위 제목·필터 영역. 진행률(제목 줄 오른쪽)을 받아 그린다 */
  renderTop: (progress: ReactNode) => ReactNode
  onExit: () => void
}

/** 이 화면에서 저장한 값으로 입력칸을 다시 채운다 (저장한 항목을 다시 열었을 때) */
function draftFrom(body: LabelPutRequest | undefined): LabelDraft {
  if (body == null) return EMPTY_DRAFT
  return { label: body.label, falsePositiveType: body.false_positive_type, memo: body.memo ?? '' }
}

const outcomeOf = (body: LabelPutRequest): QueueOutcome =>
  body.label === 'PERSON' ? 'person' : 'false_positive'

// W-05 검토 한 회차 (화면설계서 W-05 #1·#3~#10)
// 필터가 바뀌면 감싼 쪽이 key로 새로 만들어 진행 상태(입력·건너뜀·현재 위치)가 처음부터 시작한다
// - 저장: L-01 성공 → 행 상태 갱신 → 다음 처리 안 한 항목. 실패면 입력을 그대로 두고 패널에 안내
// - 건너뛰기: 서버에 저장하지 않고 이 회차에서만 센다
// - 행을 누르면 그 항목으로 옮기고 고르던 값은 버린다(이 회차에 저장한 항목이면 저장한 값으로 채움)
// - 저장 중에는 다른 항목으로 옮기거나 단축키를 쓰지 않는다
function LabelWorkspace({ items, total, renderTop, onExit }: LabelWorkspaceProps) {
  const ids = items.map((item) => item.event_id)
  const [currentIndex, setCurrentIndex] = useState<number | null>(items.length > 0 ? 0 : null)
  const [outcomes, setOutcomes] = useState<Record<string, QueueOutcome>>({})
  const [savedBodies, setSavedBodies] = useState<Record<string, LabelPutRequest>>({})
  const [draft, setDraft] = useState<LabelDraft>(EMPTY_DRAFT)
  const save = useSaveLabel()

  const current = currentIndex != null ? items[currentIndex] : null
  const eventId = current?.event_id ?? null
  const detailQuery = useEventDetail(eventId)
  const detail = detailQuery.data?.event_id === eventId ? detailQuery.data : undefined
  const rois = useRoiConfig(detail?.camera_id ?? null)
  const roi = rois.data?.rois.find((r) => r.roi_id === detail?.roi_id) ?? null
  const roiName = roi?.name ?? detail?.roi_id ?? '—'

  const values = Object.values(outcomes)
  const savedCount = values.filter((o) => o !== 'skipped').length
  const skippedCount = values.length - savedCount

  const goTo = (index: number | null, bodies: Record<string, LabelPutRequest> = savedBodies) => {
    setCurrentIndex(index)
    setDraft(draftFrom(index != null ? bodies[ids[index]] : undefined))
    save.reset()
  }

  const goNext = (from: number, nextOutcomes: Record<string, QueueOutcome>, bodies = savedBodies) => {
    const next = nextUnhandledIndex(ids, nextOutcomes, from)
    goTo(next === -1 ? null : next, bodies)
  }

  const onSave = () => {
    if (currentIndex == null || eventId == null || save.isPending) return
    const body = toLabelRequest(draft)
    if (body == null) return
    const index = currentIndex
    save.mutate(
      { eventId, body },
      {
        onSuccess: () => {
          const nextOutcomes = { ...outcomes, [eventId]: outcomeOf(body) }
          const bodies = { ...savedBodies, [eventId]: body }
          setOutcomes(nextOutcomes)
          setSavedBodies(bodies)
          goNext(index, nextOutcomes, bodies)
        },
      },
    )
  }

  const onSkip = () => {
    if (currentIndex == null || eventId == null || save.isPending) return
    // 이 회차에 이미 저장한 항목은 건너뜀으로 바꾸지 않고 다음으로만 옮긴다
    const nextOutcomes = outcomes[eventId] == null ? { ...outcomes, [eventId]: 'skipped' as const } : outcomes
    setOutcomes(nextOutcomes)
    goNext(currentIndex, nextOutcomes)
  }

  useLabelShortcuts(
    {
      onPerson: () => setDraft((d) => chooseLabel(d, 'PERSON')),
      onFalsePositive: () => setDraft((d) => chooseLabel(d, 'FALSE_POSITIVE')),
      onSkip,
    },
    currentIndex != null && !save.isPending,
  )

  const failure = saveLabelFailure(save.error)

  return (
    <>
      {renderTop(
        <LabelProgress total={total} currentIndex={currentIndex} saved={savedCount} skipped={skippedCount} />,
      )}

      <div className="grid grid-cols-[clamp(260px,21vw,360px)_minmax(0,1fr)_clamp(320px,24vw,420px)] items-stretch gap-4">
        <LabelQueue
          items={items}
          outcomes={outcomes}
          currentIndex={currentIndex}
          saved={savedCount}
          skipped={skippedCount}
          onSelect={(index) => {
            if (!save.isPending) goTo(index)
          }}
        />

        {currentIndex == null ? (
          // TODO(임시 문구, #193): 대기열을 모두 확인했을 때 문구는 화면설계서에 없다
          <div className="col-span-2 flex flex-col items-center justify-center gap-4 rounded-xl border border-line2 bg-panel">
            <p className="text-sm text-mute">대기열의 이벤트를 모두 확인했습니다.</p>
            <button
              type="button"
              onClick={onExit}
              className="h-9 rounded-full border border-line2 px-5 text-sm font-bold text-ivory hover:bg-line"
            >
              나가기
            </button>
          </div>
        ) : (
          <>
            <div className="flex min-w-0 flex-col gap-4">
              {detail != null ? (
                <>
                  <LabelVideoPanel key={detail.event_id} query={detailQuery} detail={detail} roi={roi} />
                  <LabelInfoCards query={detailQuery} detail={detail} roiName={roiName} />
                </>
              ) : (
                <DetailStatus query={detailQuery} />
              )}
            </div>
            <LabelInputPanel
              draft={draft}
              onDraftChange={setDraft}
              comparison={detail != null ? compareWithVlm(detail, draft.label) : null}
              saving={save.isPending}
              failure={failure}
              failureMessage={save.error instanceof ApiError ? save.error.message : null}
              onSave={onSave}
              onSkip={onSkip}
            />
          </>
        )}
      </div>
    </>
  )
}

/** E-02를 받기 전·실패 안내 (가운데 열 자리) */
function DetailStatus({ query }: { query: ReturnType<typeof useEventDetail> }) {
  const notFound = notFoundMessage(query.error)
  let content: ReactNode
  if (query.isPending) content = <p className="text-sm text-mute">불러오는 중입니다.</p>
  else if (notFound != null) content = <p className="text-sm text-mute">{notFound}</p>
  else
    content = (
      <>
        {/* TODO(임시 문구, #193): W-05 상세 조회 실패 문구는 화면설계서에 없다. 6장 서버 오류 문구를 쓴다 */}
        <p className="text-sm text-mute">일시적인 오류가 발생했습니다. 다시 시도하십시오.</p>
        <button
          type="button"
          onClick={() => void query.refetch()}
          className="h-8 rounded-full border border-line2 px-4 text-xs font-bold text-ivory hover:bg-line"
        >
          다시 시도
        </button>
      </>
    )
  return (
    <div className="flex min-h-[480px] flex-col items-center justify-center gap-3 rounded-xl border border-line2 bg-panel">
      {content}
    </div>
  )
}

export default LabelWorkspace
