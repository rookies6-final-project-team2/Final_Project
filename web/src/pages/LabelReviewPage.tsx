import type { ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import LabelFilterBar from '../components/labels/LabelFilterBar.tsx'
import LabelWorkspace from '../components/labels/LabelWorkspace.tsx'
import { useLabelQueue, type LabelQueueFilters } from '../hooks/useLabelQueue.ts'
import {
  filtersToQuery,
  parseListParams,
  serializeListParams,
  type EventListFilters,
  type ListSort,
} from '../lib/eventListParams.ts'
import { addDaysKst, todayKst } from '../lib/time.ts'

/**
 * W-05 정렬 (URL "sort"). 기본값이 과거순(화면설계서 W-05 #2)이라 W-02(기본 최신순)와 반대로
 * 과거순은 URL에서 생략하고 최신순일 때만 sort=desc를 남긴다
 */
function parseLabelSort(sp: URLSearchParams): ListSort {
  return sp.get('sort') === 'desc' ? 'desc' : 'asc'
}

/**
 * W-05 기간 (화면설계서 W-05 #2). 기본값은 최근 7일(오늘 KST 포함)이고 URL에 남기지 않아, 여는 날마다 다시 계산한다
 * 드롭다운에서 "전체 기간"을 고르면 기본값과 나누려고 URL에 period=all을 남긴다(W-05 화면 주소에만 쓰는 키, API로 보내지 않음)
 */
const PERIOD_ALL = 'all'

function defaultRange(): Pick<EventListFilters, 'from' | 'to'> {
  const today = todayKst()
  return { from: addDaysKst(today, -6), to: today }
}

function serializeLabelParams(
  filters: EventListFilters,
  sort: ListSort,
  periodAll: boolean,
): URLSearchParams {
  const sp = serializeListParams({ tab: 'all', sort: 'desc', filters: { ...filters, reviewStatus: null } })
  if (periodAll) sp.set('period', PERIOD_ALL)
  if (sort === 'desc') sp.set('sort', 'desc')
  return sp
}

// W-05 라벨 검토 (화면설계서 W-05, API 설계서 7.5, Figma 디자인 v0.3 "W-05_라벨 검토"·"_기타 선택")
// 제목 / 필터·진행률 / 대기열 · 영상·정보 카드 · 라벨 입력
// 이동 경로·설명 문장·[나가기]는 두지 않는다(12/17 팀 결정). 화면 이동은 헤더 메뉴로 한다(들어올 때는 "라벨 검토")
// 제목은 다른 화면처럼 본문 여백 바로 아래에서 시작한다
// 필터(기간·카메라·종류)·정렬은 W-02와 같은 URL 키로 두어 새로고침해도 유지한다. 기간 기본값은 최근 7일, "전체 기간"은 period=all
// 대기열은 E-01 label=none&sort=(기본 asc) (1차는 관제 판단 조건 없음, 12/17 결정). 필터·정렬이 바뀌면 대기열을 새로 받고 검토 회차를 새로 시작한다
function LabelReviewPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  // urlFilters: URL에 적힌 값(기간 없음 = 기본값), filters: 화면·조회에 쓰는 값(기본 기간을 채움)
  const { filters: urlFilters } = parseListParams(searchParams)
  const periodAll = searchParams.get('period') === PERIOD_ALL
  const noRange = urlFilters.from == null && urlFilters.to == null
  const filters: EventListFilters =
    noRange && !periodAll ? { ...urlFilters, ...defaultRange() } : urlFilters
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
    const merged = { ...urlFilters, ...next }
    // 기간을 바꿀 때만 period를 다시 정한다. 둘 다 비우면 "전체 기간"을 고른 것
    const nextPeriodAll =
      'from' in next || 'to' in next ? merged.from == null && merged.to == null : periodAll
    setSearchParams(serializeLabelParams(merged, sort, nextPeriodAll), { replace: true })
  }
  const changeSort = (next: ListSort) => {
    setSearchParams(serializeLabelParams(urlFilters, next, periodAll), { replace: true })
  }

  const renderTop = (progress: ReactNode) => (
    <div>
      {/* 화면 이름은 헤더 메뉴로 보이므로 다른 화면처럼 화면 읽기 프로그램용으로만 둔다 */}
      <h1 className="sr-only">라벨 검토</h1>
      {/* 필터는 왼쪽, 진행률은 오른쪽 끝(W-02 필터 줄의 정렬·초기화 배치와 같음)
          자리가 모자라면 진행 막대가 먼저 줄고, 그래도 모자라면 진행률이 다음 줄 오른쪽으로 넘어간다 */}
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        <LabelFilterBar filters={filters} onChange={changeFilters} sort={sort} onSortChange={changeSort} />
        {progress}
      </div>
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
        hasMore={queue.hasMore}
        loadingMore={queue.loadingMore}
        loadMoreFailed={queue.loadMoreFailed}
        onLoadMore={queue.loadMore}
        renderTop={renderTop}
      />
    </div>
  )
}

export default LabelReviewPage
