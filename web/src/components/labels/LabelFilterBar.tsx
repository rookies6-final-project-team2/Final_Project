import { useCameras } from '../../hooks/useCameras.ts'
import { typeLabel } from '../../lib/eventDisplay.ts'
import { ALL_TYPES, SORT_OPTIONS, type EventListFilters, type ListSort } from '../../lib/eventListParams.ts'
import DateRangeDropdown from '../DateRangeDropdown.tsx'
import Dropdown, { MultiDropdown, type DropdownOption } from '../Dropdown.tsx'

// 드롭다운 값은 문자열이라 "전체"를 ALL로 둔다
const ALL = 'ALL'

const TYPE_OPTIONS = ALL_TYPES.map((t) => ({ value: t, label: typeLabel(t) }))

type LabelFilters = Pick<EventListFilters, 'from' | 'to' | 'cameraId' | 'types'>

interface LabelFilterBarProps {
  filters: LabelFilters
  onChange: (next: Partial<LabelFilters>) => void
  sort: ListSort
  onSortChange: (sort: ListSort) => void
}

// 필터 줄 (화면설계서 W-05 #2): 기간, 카메라, 종류(다중), 정렬
// 정렬은 대시보드·이벤트 목록과 같은 드롭다운·문구("정렬 최신순 / 과거순"). 기본값은 과거순(화면설계서 W-05 #2)
// 대상(라벨 미입력) 고정 표시는 두지 않는다(12/17 팀 결정). 대기열 조건 label=none은 그대로
// TODO(임시 규칙, #193): 기간 기본값을 전체 기간으로 둔다(W-02와 같음). 화면설계서 W-05 #2 기본값은 최근 7일이지만
// 개발용 mock(11월 날짜)이 보이도록 했다. 운영 전에 최근 7일로 바꾼다
function LabelFilterBar({ filters, onChange, sort, onSortChange }: LabelFilterBarProps) {
  const cameras = useCameras()
  const cameraItems = cameras.data?.items ?? []
  const cameraOptions: DropdownOption<string>[] = [
    { value: ALL, label: '전체' },
    ...cameraItems.map((c) => ({ value: c.camera_id, label: c.name })),
  ]
  // 주소창으로 고른 camera_id가 목록에 없으면 id를 그대로 보여 "전체"로 잘못 보이지 않게 한다
  if (filters.cameraId != null && !cameraItems.some((c) => c.camera_id === filters.cameraId)) {
    cameraOptions.push({ value: filters.cameraId, label: filters.cameraId })
  }

  // 진행률과 한 줄에 놓일 때 필터는 줄지 않고 제 폭을 쓴다(줄 폭보다 길면 안에서 줄바꿈)
  return (
    <div className="flex max-w-full shrink-0 flex-wrap items-center gap-2">
      <DateRangeDropdown
        label="기간"
        from={filters.from}
        to={filters.to}
        onChange={(from, to) => onChange({ from, to })}
      />
      <Dropdown
        label="카메라"
        value={filters.cameraId ?? ALL}
        options={cameraOptions}
        onChange={(v) => onChange({ cameraId: v === ALL ? null : v })}
      />
      <MultiDropdown
        label="종류"
        values={filters.types}
        options={TYPE_OPTIONS}
        onChange={(types) => onChange({ types })}
      />
      <Dropdown label="정렬" value={sort} options={SORT_OPTIONS} onChange={onSortChange} />
    </div>
  )
}

export default LabelFilterBar
