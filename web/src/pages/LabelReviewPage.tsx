import type { ReactNode } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import LabelFilterBar from '../components/labels/LabelFilterBar.tsx'
import LabelWorkspace from '../components/labels/LabelWorkspace.tsx'
import { useLabelQueue, type LabelQueueFilters } from '../hooks/useLabelQueue.ts'
import {
  DEFAULT_FILTERS,
  filtersToQuery,
  parseListParams,
  serializeListParams,
  type EventListFilters,
  type ListSort,
} from '../lib/eventListParams.ts'

/**
 * W-05 정렬 (URL "sort"). 기본값이 과거순(화면설계서 W-05 #2)이라 W-02(기본 최신순)와 반대로
 * 과거순은 URL에서 생략하고 최신순일 때만 sort=desc를 남긴다
 */
function parseLabelSort(sp: URLSearchParams): ListSort {
  return sp.get('sort') === 'desc' ? 'desc' : 'asc'
}

function serializeLabelParams(filters: EventListFilters, sort: ListSort): URLSearchParams {
  const sp = serializeListParams({ tab: 'all', sort: 'desc', filters: { ...filters, reviewStatus: null } })
  if (sort === 'desc') sp.set('sort', 'desc')
  return sp
}

/** [나가기]: W-02 판단 완료 탭 (화면설계서 2.1) */
const DONE_TAB_PATH = `/events?${serializeListParams({ tab: 'done', sort: 'desc', filters: DEFAULT_FILTERS })}`

// W-05 라벨 검토 (화면설계서 W-05, API 설계서 7.5, Figma 디자인 v0.3 "W-05_라벨 검토"·"_기타 선택")
// 제목·설명 / 진행률·[나가기] / 필터 / 대기열 · 영상·정보 카드 · 라벨 입력
// 이동 경로는 두지 않는다(12/17 팀 결정). 제목은 다른 화면처럼 본문 여백 바로 아래에서 시작한다
// 필터(기간·카메라·종류)·정렬은 W-02와 같은 URL 키로 두어 새로고침해도 유지한다
// 대기열은 E-01 label=none&sort=(기본 asc) (1차는 관제 판단 조건 없음, 12/17 결정). 필터·정렬이 바뀌면 대기열을 새로 받고 검토 회차를 새로 시작한다
function LabelReviewPage() {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const { filters } = parseListParams(searchParams)
  const sort = parseLabelSort(searchParams)
  const query = filtersToQuery(filters)
  const queueFilters: LabelQueueFilters = {
    from: query.from,
    to: query.to,
    cameraId: filters.cameraId ?? undefined,
    types: query.type,
    sort,
  }
  const queue = useLabelQueue(queueFilters)

  const changeFilters = (next: Partial<EventListFilters>) => {
    setSearchParams(serializeLabelParams({ ...filters, ...next }, sort), { replace: true })
  }
  const changeSort = (next: ListSort) => {
    setSearchParams(serializeLabelParams(filters, next), { replace: true })
  }
  const exit = () => navigate(DONE_TAB_PATH)

  const renderTop = (progress: ReactNode) => (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-x-8 gap-y-3">
        <div className="flex min-w-0 flex-1 flex-col gap-2">
          <h1 className="text-xl font-bold text-ivory">라벨 검토</h1>
          {/* Figma 문구는 "판단 완료 이벤트의…". 1차 대기열은 판단 대기도 포함해(12/17 결정) 대상을 넓혀 적는다
              TODO(문서 확인, #193): D-01·D-02 구현 뒤 대기열 조건과 함께 문구 재검토 */}
          <p className="text-[13px] text-mute">
            라벨이 없는 이벤트의 탐지 결과를 입력하십시오. 입력한 라벨은 모델 개선 데이터로 활용됩니다.
          </p>
        </div>
        <div className="flex items-center gap-5">
          {progress}
          <button
            type="button"
            onClick={exit}
            className="h-9 rounded-full border border-line2 px-5 text-sm font-bold text-ivory hover:bg-line"
          >
            나가기
          </button>
        </div>
      </div>
      <LabelFilterBar filters={filters} onChange={changeFilters} sort={sort} onSortChange={changeSort} />
    </div>
  )

  if (queue.data == null || queue.data.items.length === 0) {
    let message: ReactNode
    if (queue.isPending) message = <p className="text-sm text-mute">불러오는 중입니다.</p>
    else if (queue.isError)
      message = (
        <>
          {/* TODO(임시 문구, #193): 대기열 조회 실패 문구는 화면설계서에 없다. 6장 서버 오류 문구를 쓴다 */}
          <p className="text-sm text-mute">일시적인 오류가 발생했습니다. 다시 시도하십시오.</p>
          <button
            type="button"
            onClick={() => void queue.refetch()}
            className="h-8 rounded-full border border-line2 px-4 text-xs font-bold text-ivory hover:bg-line"
          >
            다시 시도
          </button>
        </>
      )
    // TODO(임시 문구, #193): 대기열 0건 문구는 화면설계서에 없다
    else message = <p className="text-sm text-mute">라벨을 입력할 이벤트가 없습니다.</p>

    return (
      <div className="flex flex-col gap-4">
        {renderTop(null)}
        <div className="flex min-h-[320px] flex-col items-center justify-center gap-3 rounded-xl border border-line2 bg-panel">
          {message}
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      {/* 필터·정렬이 바뀌면 새 대기열로 검토 회차를 처음부터 */}
      <LabelWorkspace
        key={JSON.stringify(queueFilters)}
        items={queue.data.items}
        total={queue.data.total}
        renderTop={renderTop}
        onExit={exit}
      />
    </div>
  )
}

export default LabelReviewPage
