import { fieldLabelClass, inputClass } from './roiFormStyles.ts'

// W-04 오른쪽 패널 입력 부품 (Figma 디자인 v0.3 "W-04_ROI설정": 입력칸 높이 34·글자 13, 이름 12)

interface ToggleProps {
  checked: boolean
  onChange: (checked: boolean) => void
  label: string
}

/** 사용 토글 (화면설계서 W-04 #7). 켜짐은 밝은 바탕 */
export function Toggle({ checked, onChange, label }: ToggleProps) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={(e) => {
        e.stopPropagation()
        onChange(!checked)
      }}
      className={`relative h-[18px] w-8 shrink-0 rounded-full transition-colors ${checked ? 'bg-ivory' : 'bg-line2'}`}
    >
      <span
        aria-hidden
        className={`absolute top-0.5 size-3.5 rounded-full transition-[left] ${checked ? 'left-4 bg-night' : 'left-0.5 bg-mute'}`}
      />
    </button>
  )
}

export function FieldError({ id, message }: { id: string; message: string | undefined }) {
  if (message == null) return null
  return (
    <p id={id} className="mt-1 text-xs leading-4 text-red">
      {message}
    </p>
  )
}

interface SecondsFieldProps {
  id: string
  label: string
  /** 이름 뒤 보조 글자 (예: "10초~10분") */
  hint?: string
  value: string
  onChange: (text: string) => void
  placeholder?: string
  error: string | undefined
}

/** 시간 입력칸(초). 소수 입력 허용 (화면설계서 W-04 "시간 단위") */
export function SecondsField({ id, label, hint, value, onChange, placeholder, error }: SecondsFieldProps) {
  const errorId = `${id}-error`
  return (
    <div className="min-w-0">
      <label htmlFor={id} className={fieldLabelClass}>
        {label}(초){hint != null && <span className="ml-1">· {hint}</span>}
      </label>
      <input
        id={id}
        type="text"
        inputMode="decimal"
        autoComplete="off"
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error != null}
        aria-describedby={error != null ? errorId : undefined}
        className={inputClass(error != null)}
      />
      <FieldError id={errorId} message={error} />
    </div>
  )
}
