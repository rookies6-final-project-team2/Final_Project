import { useCameras } from '../../hooks/useCameras.ts'
import { reviewStatusDisplay, typeLabel } from '../../lib/eventDisplay.ts'
import {
  ALL_TYPES,
  isDefaultFilters,
  reviewStatusOptionsFor,
  type EventListFilters,
  type ListSort,
  type Tab,
} from '../../lib/eventListParams.ts'
import type { Camera } from '../../types/camera.ts'
import type { ReviewStatus } from '../../types/event.ts'
import DateRangeDropdown from '../DateRangeDropdown.tsx'
import Dropdown, { MultiDropdown, type DropdownOption } from '../Dropdown.tsx'

// 드롭다운 값은 문자열이라 "전체"를 ALL로 둔다
const ALL = 'ALL'

const SORT_OPTIONS: DropdownOption<ListSort>[] = [
  { value: 'desc', label: '최신순' },
  { value: 'asc', label: '과거순' },
]

/**
 * 카메라 필터 선택지: 전체 + C-01 카메라 이름. 불러오기 전·실패면 전체만
 * 선택한 camera_id(주소창 등)가 목록에 없으면 그 id를 이름 대신 보여 "전체"로 잘못 보이지 않게 한다
 */
function cameraOptions(cameras: readonly Camera[], selected: string | null): DropdownOption<string>[] {
  const options = [
    { value: ALL, label: '전체' },
    ...cameras.map((c) => ({ value: c.camera_id, label: c.name })),
  ]
  if (selected != null && !cameras.some((c) => c.camera_id === selected)) {
    options.push({ value: selected, label: selected })
  }
  return options
}

const TYPE_OPTIONS = ALL_TYPES.map((t) => ({ value: t, label: typeLabel(t) }))

interface EventFilterBarProps {
  tab: Tab
  sort: ListSort
  filters: EventListFilters
  onFiltersChange: (next: Partial<EventListFilters>) => void
  onSortChange: (sort: ListSort) => void
  onReset: () => void
}

// 필터 줄 (화면설계서 W-02 #2·#3): 기간, 카메라, 종류(다중), 관제 판단 / 정렬, [초기화]
// 판단 대기 탭은 관제 판단 필터 없음. 출동 권고는 필터 없이 강조로만 표시한다
function EventFilterBar({
  tab,
  sort,
  filters,
  onFiltersChange,
  onSortChange,
  onReset,
}: EventFilterBarProps) {
  const cameras = useCameras()
  const cameraItems = cameras.data?.items ?? []
  const reviewOptions: DropdownOption<ReviewStatus | typeof ALL>[] = [
    { value: ALL, label: '전체' },
    ...reviewStatusOptionsFor(tab).map((s) => ({
      value: s,
      label: reviewStatusDisplay(s).label,
    })),
  ]

  return (
    <div className="flex flex-wrap items-center gap-2">
      <DateRangeDropdown
        label="기간"
        from={filters.from}
        to={filters.to}
        onChange={(from, to) => onFiltersChange({ from, to })}
      />
      <Dropdown
        label="카메라"
        value={filters.cameraId ?? ALL}
        options={cameraOptions(cameraItems, filters.cameraId)}
        onChange={(v) => onFiltersChange({ cameraId: v === ALL ? null : v })}
      />
      <MultiDropdown
        label="종류"
        values={filters.types}
        options={TYPE_OPTIONS}
        onChange={(types) => onFiltersChange({ types })}
      />
      {tab !== 'waiting' && (
        <Dropdown
          label="관제 판단"
          value={filters.reviewStatus ?? ALL}
          options={reviewOptions}
          onChange={(v) =>
            onFiltersChange({ reviewStatus: v === ALL ? null : v })
          }
        />
      )}

      <div className="ml-auto flex items-center gap-2">
        <Dropdown
          label="정렬"
          value={sort}
          options={SORT_OPTIONS}
          onChange={onSortChange}
          align="right"
        />
        <button
          type="button"
          onClick={onReset}
          disabled={isDefaultFilters(filters)}
          className="h-9 rounded-full border border-line2 px-4 text-sm font-bold text-ivory hover:bg-raised disabled:cursor-not-allowed disabled:opacity-40"
        >
          초기화
        </button>
      </div>
    </div>
  )
}

export default EventFilterBar
