// W-04 입력칸 모양 (Figma 디자인 v0.3 "W-04_ROI설정": 입력칸 높이 34·글자 13, 이름 12)

/** 왼쪽 편집 영역 카드 틀 (도구 막대·캔버스 틀이 같이 쓴다). 안쪽 여백은 각자 12px */
export const panelCardClass = 'rounded-xl border border-line bg-panel'

export const fieldLabelClass = 'mb-1.5 block text-xs text-faint'

export function inputClass(invalid: boolean): string {
  return `h-[34px] w-full rounded-lg border bg-night px-3 text-[13px] text-ivory placeholder:text-faint focus:outline-none ${
    invalid ? 'border-red' : 'border-field-line focus:border-mute'
  }`
}
