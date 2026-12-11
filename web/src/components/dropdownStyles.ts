// 필터 줄 펼침 요소(드롭다운·기간 선택) 공통 모양

/** 접힌 버튼: "이름 값 ⌄" 둥근 테두리 */
export function dropdownButtonClass(open: boolean): string {
  return `flex h-9 items-center gap-2 whitespace-nowrap rounded-full border px-4 text-sm hover:bg-raised ${
    open ? 'border-ivory' : 'border-line2'
  }`
}

/** 펼친 판: raised 배경, line2 테두리, 둥근 모서리, 그림자 */
export const dropdownPanelClass =
  'absolute z-20 mt-1.5 overflow-hidden rounded-lg border border-line2 bg-raised shadow-lg'
