import { EVENT_COLUMNS, eventGridCols } from './eventColumns.ts'

// 이벤트 표 열 이름 줄 (화면설계서 W-02 #4). 그룹 상자 안 맨 위에 둔다
// 모든 탭에서 같은 열 이름을 쓴다. 정렬 상태는 필터 줄의 정렬 드롭다운으로만 보여 준다
// 행과 같은 grid 기준이고 스크롤바 자리(event-grid-gutter)를 같이 확보해 열 위치를 맞춘다
function EventTableHeader() {
  return (
    <div className="event-grid-gutter border-b border-line2 bg-line">
      <div className={`${eventGridCols} h-[34px] text-[13px] font-medium whitespace-nowrap text-ivory/75`}>
        {EVENT_COLUMNS.map(({ key, name, align, className = '' }) => (
          <span
            key={key}
            className={`${align === 'center' ? 'text-center' : ''} ${className}`}
          >
            {name}
          </span>
        ))}
      </div>
    </div>
  )
}

export default EventTableHeader
