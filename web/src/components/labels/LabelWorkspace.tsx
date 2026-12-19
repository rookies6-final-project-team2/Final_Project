import { useEffect, useRef, useState, type ReactNode } from 'react'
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
import LabelLoadMore from './LabelLoadMore.tsx'
import LabelProgress from './LabelProgress.tsx'
import LabelQueue from './LabelQueue.tsx'
import LabelVideoPanel from './LabelVideoPanel.tsx'

interface LabelWorkspaceProps {
  /** 대기열 (받은 순서대로 고정, [더 불러오기]로 뒤에 이어 붙음. useLabelQueue) */
  items: EventListItem[]
  /** 처음 받을 때의 전체 미입력 건수 */
  total: number
  /** 서버에 남은 이벤트가 있음 */
  hasMore: boolean
  loadingMore: boolean
  loadMoreFailed: boolean
  onLoadMore: () => void
  /** 대기열 위 제목·필터 영역. 진행률(제목 줄 오른쪽)을 받아 그린다 */
  renderTop: (progress: ReactNode) => ReactNode
}

/** 이 화면에서 저장한 값으로 입력칸을 다시 채운다 (저장한 항목을 다시 열었을 때) */
function draftFrom(body: LabelPutRequest | undefined): LabelDraft {
  if (body == null) return EMPTY_DRAFT
  return { label: body.label, falsePositiveType: body.false_positive_type, memo: body.memo ?? '' }
}

const outcomeOf = (body: LabelPutRequest): QueueOutcome =>
  body.label === 'PERSON' ? 'person' : 'false_positive'

// W-05 검토 한 회차 (화면설계서 W-05 #1·#3~#10)
// 필터·정렬이 바뀌면 감싼 쪽이 key로 새로 만들어 진행 상태(입력 건수·현재 위치)가 처음부터 시작한다
// - 저장: L-01 성공 → 행 상태 갱신 → 다음 미입력 항목. 실패면 입력을 그대로 두고 패널에 안내
// - [건너뛰기]는 두지 않는다(12/17 팀 결정). 판단이 애매하면 대기열에서 다른 행을 눌러 옮긴다
// - 행을 누르면 그 항목으로 옮기고 고르던 값은 버린다(이 회차에 저장한 항목이면 저장한 값으로 채움)
// - 저장 중에는 다른 항목으로 옮기거나 단축키를 쓰지 않는다
// - 단축키 1·2는 입력 패널 안에서만 듣는다. 항목이 바뀌면(저장 후 다음, 행 선택, 더 불러오기) 패널로 초점을 옮겨
//   바로 1·2를 쓸 수 있게 한다. 처음 그릴 때는 초점이 아무 데도 없을(body) 때만 옮긴다
//   (필터를 바꾸면 새 대기열을 받는 동안 필터 줄이 다시 그려져 초점이 body로 빠지므로 이때도 패널로 옮겨진다)
// - 받은 항목을 모두 입력한 뒤 [더 불러오기]로 새 항목이 붙으면 그 첫 항목으로 옮긴다
function LabelWorkspace({
  items,
  total,
  hasMore,
  loadingMore,
  loadMoreFailed,
  onLoadMore,
  renderTop,
}: LabelWorkspaceProps) {
  const ids = items.map((item) => item.event_id)
  const [currentIndex, setCurrentIndex] = useState<number | null>(items.length > 0 ? 0 : null)
  const [outcomes, setOutcomes] = useState<Record<string, QueueOutcome>>({})
  const [savedBodies, setSavedBodies] = useState<Record<string, LabelPutRequest>>({})
  const [draft, setDraft] = useState<LabelDraft>(EMPTY_DRAFT)
  const save = useSaveLabel()
  const panelRef = useRef<HTMLElement>(null)

  // [더 불러오기]로 항목이 늘었을 때, 모두 입력해 둔 상태였으면 새로 받은 첫 항목으로 옮긴다(렌더 중에 맞춤)
  const [prevLength, setPrevLength] = useState(items.length)
  if (items.length !== prevLength) {
    setPrevLength(items.length)
    if (currentIndex == null && items.length > prevLength) {
      setCurrentIndex(prevLength)
      setDraft(EMPTY_DRAFT)
    }
  }
  const loadMore = (
    <LabelLoadMore loading={loadingMore} failed={loadMoreFailed} onLoad={onLoadMore} />
  )

  const current = currentIndex != null ? items[currentIndex] : null
  const eventId = current?.event_id ?? null
  const detailQuery = useEventDetail(eventId)
  const detail = detailQuery.data?.event_id === eventId ? detailQuery.data : undefined
  // R-01은 정보 카드의 ROI 이름(rois[].name)을 찾는 데만 쓴다. 감시 구역은 영상에 그리지 않는다(12/17 팀 결정)
  // W-03과 같이 R-01 실패·ROI 없음·이름 없음이면 roi_id로 보인다
  const rois = useRoiConfig(detail?.camera_id ?? null)
  const roiName =
    rois.data?.rois.find((r) => r.roi_id === detail?.roi_id)?.name?.trim() || detail?.roi_id || '—'

  const savedCount = Object.keys(outcomes).length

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

  useLabelShortcuts(
    {
      onPerson: () => setDraft((d) => chooseLabel(d, 'PERSON')),
      onFalsePositive: () => setDraft((d) => chooseLabel(d, 'FALSE_POSITIVE')),
    },
    panelRef,
    currentIndex != null && !save.isPending,
  )

  // 항목이 바뀌면 입력 패널로 초점 (위 주석). 처음(이전 값 undefined)은 초점이 body일 때만
  // 같은 항목으로 다시 실행되면(개발 모드 StrictMode의 두 번 실행) 옮기지 않는다
  const focusedId = useRef<string | null | undefined>(undefined)
  useEffect(() => {
    const prev = focusedId.current
    focusedId.current = eventId
    if (eventId == null || prev === eventId) return
    if (prev === undefined && document.activeElement !== document.body) return
    panelRef.current?.focus({ preventScroll: true })
  }, [eventId])

  const failure = saveLabelFailure(save.error)

  return (
    <>
      {renderTop(
        <LabelProgress total={total} currentIndex={currentIndex} saved={savedCount} hasMore={hasMore} />,
      )}

      <div className="grid grid-cols-[clamp(260px,21vw,360px)_minmax(0,1fr)_clamp(320px,24vw,420px)] items-stretch gap-4">
        <LabelQueue
          items={items}
          outcomes={outcomes}
          currentIndex={currentIndex}
          onSelect={(index) => {
            if (save.isPending) return
            goTo(index)
            // 지금 항목을 다시 누르면 eventId가 그대로라 아래 effect가 돌지 않으므로 여기서 초점을 옮긴다
            if (index === currentIndex) panelRef.current?.focus({ preventScroll: true })
          }}
          footer={hasMore ? loadMore : undefined}
        />

        {currentIndex == null ? (
          // TODO(임시 문구, #193): 대기열에 모두 라벨을 입력했을 때 문구는 화면설계서에 없다
          // 서버에 남은 이벤트가 있으면 받은 것만 끝난 것이라 [더 불러오기]를 함께 둔다
          <div className="col-span-2 flex flex-col items-center justify-center gap-4 rounded-xl border border-line2 bg-panel">
            <p className="text-sm text-mute">
              {hasMore
                ? '불러온 이벤트에 모두 라벨을 입력했습니다.'
                : '대기열의 이벤트에 모두 라벨을 입력했습니다.'}
            </p>
            {hasMore && loadMore}
          </div>
        ) : (
          <>
            <div className="flex min-w-0 flex-col gap-4">
              {detail != null ? (
                <>
                  <LabelVideoPanel key={detail.event_id} query={detailQuery} detail={detail} />
                  <LabelInfoCards query={detailQuery} detail={detail} roiName={roiName} />
                </>
              ) : (
                <DetailStatus query={detailQuery} />
              )}
            </div>
            <LabelInputPanel
              ref={panelRef}
              draft={draft}
              onDraftChange={setDraft}
              comparison={detail != null ? compareWithVlm(detail, draft.label) : null}
              saving={save.isPending}
              failure={failure}
              failureMessage={save.error instanceof ApiError ? save.error.message : null}
              onSave={onSave}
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
