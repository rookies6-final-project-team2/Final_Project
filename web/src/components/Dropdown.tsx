import {
  useCallback,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
} from 'react'
import { useDismiss } from '../hooks/useDismiss.ts'
import Chevron from './Chevron.tsx'
import { dropdownButtonClass, dropdownPanelClass } from './dropdownStyles.ts'

export interface DropdownOption<T extends string> {
  value: T
  label: string
}

interface ListboxProps {
  /** 버튼 앞쪽 흐린 이름 (예: "정렬") */
  label: string
  /** 버튼에 보일 현재 값 */
  display: string
  optionLabels: string[]
  isSelected: (index: number) => boolean
  onPick: (index: number) => void
  /** 단일 선택은 고르면 닫고, 다중 선택은 열어 둔다 */
  multiple: boolean
  /** 펼친 목록 정렬 (필터 줄 오른쪽 끝이면 right) */
  align: 'left' | 'right'
}

// 펼침 목록 공통부: 바깥 클릭·Esc로 닫기, 방향키·Home·End로 이동, Enter·Space로 고르기
// 포커스는 버튼에 두고 aria-activedescendant로 현재 항목을 알린다
// 버튼은 선택 전용 combobox 역할(ARIA 1.2). button 역할에는 aria-activedescendant를 쓸 수 없다(WCAG 4.1.2, #210)
// 이름은 흐린 이름 + 현재 값 (예: "정렬 과거순")
function Listbox({
  label,
  display,
  optionLabels,
  isSelected,
  onPick,
  multiple,
  align,
}: ListboxProps) {
  const [open, setOpen] = useState(false)
  const [activeIndex, setActiveIndex] = useState(0)
  const rootRef = useRef<HTMLDivElement>(null)
  const listId = useId()
  const labelId = `${listId}-label`
  const valueId = `${listId}-value`
  const count = optionLabels.length

  const close = useCallback(() => setOpen(false), [])
  useDismiss(rootRef, open, close)

  const openList = () => {
    const first = optionLabels.findIndex((_, i) => isSelected(i))
    setActiveIndex(Math.max(0, first))
    setOpen(true)
  }

  const pick = (index: number) => {
    if (index < 0 || index >= count) return
    onPick(index)
    if (!multiple) setOpen(false)
  }

  const onKeyDown = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (!open) {
      if (['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(e.key)) {
        e.preventDefault()
        openList()
      }
      return
    }
    switch (e.key) {
      case 'ArrowDown':
        e.preventDefault()
        setActiveIndex((i) => (i + 1) % count)
        break
      case 'ArrowUp':
        e.preventDefault()
        setActiveIndex((i) => (i - 1 + count) % count)
        break
      case 'Home':
        e.preventDefault()
        setActiveIndex(0)
        break
      case 'End':
        e.preventDefault()
        setActiveIndex(count - 1)
        break
      case 'Enter':
      case ' ':
        e.preventDefault()
        pick(activeIndex)
        break
      case 'Escape':
        e.preventDefault()
        setOpen(false)
        break
      case 'Tab':
        setOpen(false)
        break
    }
  }

  return (
    <div ref={rootRef} className="relative">
      <button
        type="button"
        role="combobox"
        aria-labelledby={`${labelId} ${valueId}`}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        aria-activedescendant={open ? `${listId}-${activeIndex}` : undefined}
        onClick={() => (open ? setOpen(false) : openList())}
        onKeyDown={onKeyDown}
        className={dropdownButtonClass(open)}
      >
        <span id={labelId} className="text-faint">{label}</span>
        <span id={valueId} className="text-ivory">{display}</span>
        <Chevron open={open} />
      </button>

      {open && (
        <ul
          id={listId}
          role="listbox"
          aria-label={label}
          aria-multiselectable={multiple || undefined}
          // 최소 폭은 버튼 폭, 내용이 길면 늘어난다. 버튼 바로 아래 같은 쪽 가장자리에 맞춘다
          className={`${dropdownPanelClass} ${align === 'right' ? 'right-0' : 'left-0'} w-max min-w-full py-1`}
        >
          {optionLabels.map((optionLabel, index) => {
            const selected = isSelected(index)
            return (
              <li
                key={optionLabel}
                id={`${listId}-${index}`}
                role="option"
                aria-selected={selected}
                // 버튼에서 포커스가 빠지지 않게 mousedown 기본 동작을 막는다
                onMouseDown={(e) => e.preventDefault()}
                onMouseEnter={() => setActiveIndex(index)}
                onClick={() => pick(index)}
                // 좌우 여백은 버튼(px-4)과 같게 해서 글자 시작 위치를 맞춘다
                className={`flex cursor-pointer items-center gap-2 whitespace-nowrap px-4 py-1.5 text-sm text-ivory ${
                  index === activeIndex ? 'bg-panel' : ''
                }`}
              >
                <span aria-hidden className="w-3 text-xs">
                  {selected ? '✓' : ''}
                </span>
                {optionLabel}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}

interface DropdownProps<T extends string> {
  label: string
  value: T
  options: DropdownOption<T>[]
  onChange: (value: T) => void
  align?: 'left' | 'right'
}

// 단일 선택 드롭다운 (정렬, 카메라, 관제 판단)
function Dropdown<T extends string>({
  label,
  value,
  options,
  onChange,
  align = 'left',
}: DropdownProps<T>) {
  const selected = options.find((o) => o.value === value) ?? options[0]
  return (
    <Listbox
      label={label}
      display={selected?.label ?? ''}
      optionLabels={options.map((o) => o.label)}
      isSelected={(i) => options[i].value === selected?.value}
      onPick={(i) => onChange(options[i].value)}
      multiple={false}
      align={align}
    />
  )
}

interface MultiDropdownProps<T extends string> {
  label: string
  values: T[]
  options: DropdownOption<T>[]
  onChange: (values: T[]) => void
  /** 버튼 문구. 기본은 고른 항목 이름을 쉼표로 잇는다 */
  display?: (selected: DropdownOption<T>[]) => string
  /** 이보다 적게는 해제할 수 없다 (기본 1: 마지막 하나는 해제 불가) */
  minSelected?: number
  align?: 'left' | 'right'
}

// 다중 선택 드롭다운 (종류). 고르면 토글하고 목록은 열어 둔다. 값 순서는 options 순서를 따른다
export function MultiDropdown<T extends string>({
  label,
  values,
  options,
  onChange,
  display = (selected) => (selected.length === options.length ? '전체' : selected.map((o) => o.label).join(', ')),
  minSelected = 1,
  align = 'left',
}: MultiDropdownProps<T>) {
  const selected = options.filter((o) => values.includes(o.value))
  const toggle = (index: number) => {
    const value = options[index].value
    if (values.includes(value)) {
      if (values.length <= minSelected) return
      onChange(options.filter((o) => o.value !== value && values.includes(o.value)).map((o) => o.value))
    } else {
      onChange(options.filter((o) => o.value === value || values.includes(o.value)).map((o) => o.value))
    }
  }
  return (
    <Listbox
      label={label}
      display={display(selected)}
      optionLabels={options.map((o) => o.label)}
      isSelected={(i) => values.includes(options[i].value)}
      onPick={toggle}
      multiple
      align={align}
    />
  )
}

export default Dropdown
