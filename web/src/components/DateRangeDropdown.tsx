import { useCallback, useId, useRef, useState, type KeyboardEvent } from 'react'
import { useDismiss } from '../hooks/useDismiss.ts'
import { addDaysKst, todayKst } from '../lib/time.ts'
import Chevron from './Chevron.tsx'
import { dropdownButtonClass, dropdownPanelClass } from './dropdownStyles.ts'

interface DateRangeDropdownProps {
  label: string
  /** 시작일 "YYYY-MM-DD" (KST). null이면 제한 없음 */
  from: string | null
  /** 종료일 "YYYY-MM-DD" (KST). null이면 제한 없음 */
  to: string | null
  onChange: (from: string | null, to: string | null) => void
}

/** 버튼 문구: 전체 / "2026-11-23 00:00 ~ 23:59"(하루) / "2026-11-22 ~ 2026-11-23" */
function rangeText(from: string | null, to: string | null): string {
  if (!from && !to) return '전체'
  if (from && to && from === to) return `${from} 00:00 ~ 23:59`
  return `${from ?? ''} ~ ${to ?? ''}`.trim()
}

// 달력 아이콘·펼친 달력도 다크 테마로 그리도록 color-scheme을 입력칸에 직접 지정한다
// 폭은 지정하지 않는다: 브라우저 기본 폭이 날짜와 달력 아이콘이 다 들어가는 폭이라 잘리지 않는다
const inputClass =
  'h-8 rounded border border-line2 bg-panel px-2 text-sm text-ivory [color-scheme:dark] focus:border-ivory focus:outline-none'

// 기간 선택 (화면설계서 W-02 #2). KST 하루 단위로 고른다
// 빠른 선택(전체 기간·오늘·최근 7일)은 바로 적용, 직접 지정은 [적용]으로 반영
function DateRangeDropdown({ label, from, to, onChange }: DateRangeDropdownProps) {
  const [open, setOpen] = useState(false)
  const [draftFrom, setDraftFrom] = useState('')
  const [draftTo, setDraftTo] = useState('')
  const rootRef = useRef<HTMLDivElement>(null)
  const buttonRef = useRef<HTMLButtonElement>(null)
  const panelId = useId()

  const close = useCallback(() => setOpen(false), [])
  useDismiss(rootRef, open, close)

  const openPanel = () => {
    setDraftFrom(from ?? '')
    setDraftTo(to ?? '')
    setOpen(true)
  }

  const apply = (nextFrom: string | null, nextTo: string | null) => {
    onChange(nextFrom, nextTo)
    setOpen(false)
    buttonRef.current?.focus()
  }

  const onPanelKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Escape') {
      e.preventDefault()
      setOpen(false)
      buttonRef.current?.focus()
    }
  }

  const today = todayKst()
  const presets: { label: string; from: string | null; to: string | null }[] = [
    { label: '전체 기간', from: null, to: null },
    { label: '오늘', from: today, to: today },
    { label: '최근 7일', from: addDaysKst(today, -6), to: today },
  ]

  const invalidOrder = draftFrom !== '' && draftTo !== '' && draftFrom > draftTo
  const canApply = (draftFrom !== '' || draftTo !== '') && !invalidOrder

  return (
    <div ref={rootRef} className="relative">
      <button
        ref={buttonRef}
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        onClick={() => (open ? setOpen(false) : openPanel())}
        onKeyDown={(e) => {
          if (e.key === 'Escape' && open) {
            e.preventDefault()
            setOpen(false)
          }
        }}
        className={dropdownButtonClass(open)}
      >
        <span className="text-faint">{label}</span>
        <span className="text-ivory">{rangeText(from, to)}</span>
        <Chevron open={open} />
      </button>

      {open && (
        <div
          id={panelId}
          role="dialog"
          aria-label={`${label} 선택`}
          onKeyDown={onPanelKeyDown}
          className={`${dropdownPanelClass} left-0 w-max p-3`}
        >
          {/* 패널 폭은 내용(프리셋 줄, 날짜 입력 줄 중 넓은 쪽)에 맞춘다 */}
          <div className="flex flex-nowrap gap-1.5">
            {presets.map((p) => {
              const active = p.from === from && p.to === to
              return (
                <button
                  key={p.label}
                  type="button"
                  onClick={() => apply(p.from, p.to)}
                  className={`whitespace-nowrap rounded-full border px-2.5 py-1 text-xs text-ivory hover:bg-panel ${
                    active ? 'border-ivory' : 'border-line2'
                  }`}
                >
                  {active && <span aria-hidden>✓ </span>}
                  {p.label}
                </button>
              )
            })}
          </div>

          <div className="mt-3 border-t border-line pt-3">
            <p className="mb-2 text-xs text-mute">직접 지정 (KST, 하루 단위)</p>
            {/* 시작일·종료일을 세로로 놓는다 */}
            <div className="grid grid-cols-[auto_auto] items-center justify-start gap-x-3 gap-y-2">
              <label htmlFor={`${panelId}-from`} className="text-xs text-mute">
                시작일
              </label>
              <input
                id={`${panelId}-from`}
                type="date"
                value={draftFrom}
                max={draftTo || undefined}
                onChange={(e) => setDraftFrom(e.target.value)}
                className={inputClass}
              />
              <label htmlFor={`${panelId}-to`} className="text-xs text-mute">
                종료일
              </label>
              <input
                id={`${panelId}-to`}
                type="date"
                value={draftTo}
                min={draftFrom || undefined}
                onChange={(e) => setDraftTo(e.target.value)}
                className={inputClass}
              />
            </div>
            {invalidOrder && (
              <p role="alert" className="mt-2 text-xs text-red">
                시작일은 종료일보다 늦을 수 없습니다.
              </p>
            )}
            <div className="mt-3 flex justify-end">
              <button
                type="button"
                disabled={!canApply}
                onClick={() => apply(draftFrom || null, draftTo || null)}
                className="rounded bg-ivory px-3 py-1.5 text-xs font-bold text-night hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
              >
                적용
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default DateRangeDropdown
