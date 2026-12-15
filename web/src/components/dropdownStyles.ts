// 필터 줄 펼침 요소(드롭다운·기간 선택) 공통 모양

export function dropdownButtonClass(open: boolean): string {
  return `flex h-9 items-center gap-2 whitespace-nowrap rounded-full border px-4 text-sm hover:bg-raised ${
    open ? 'border-ivory' : 'border-line2'
  }`
}

export const dropdownPanelClass =
  'absolute z-20 mt-1.5 overflow-hidden rounded-lg border border-line2 bg-raised shadow-lg'
