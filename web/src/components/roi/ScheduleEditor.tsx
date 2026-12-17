import { isOvernight, scheduleSummary, WEEKDAYS, type ScheduleDraft } from '../../lib/roiSchedule.ts'
import { FieldError } from './RoiFormControls.tsx'
import { fieldLabelClass, inputClass } from './roiFormStyles.ts'

interface ScheduleEditorProps {
  id: string
  schedule: ScheduleDraft
  onChange: (patch: Partial<ScheduleDraft>) => void
  error: string | undefined
}

// 규칙 시간대 (화면설계서 W-04 #7 "요일·시간대", Figma 디자인 v0.3 침입 규칙 카드)
// - "항상 판정"을 켜면 schedule=null (판정 정의서 3.2)
// - 시간대 창 1개: 요일 7개 + 시작·끝. 끝이 시작보다 이르면 "다음 날"
// - 저장된 창이 2개 이상이면 요약만 보여 주고 고치지 않는다(그대로 저장)
//   TODO(임시 규칙, #185): 여러 시간대 편집은 문서·Figma에 없다
function ScheduleEditor({ id, schedule, onChange, error }: ScheduleEditorProps) {
  const errorId = `${id}-error`
  const alwaysId = `${id}-always`

  if (schedule.locked != null) {
    return (
      <div className="mt-4">
        <p className={fieldLabelClass}>시간대 (Asia/Seoul)</p>
        <p className="text-[13px] text-ivory">{scheduleSummary(schedule.locked)}</p>
        <p className="mt-1 text-xs text-faint">여러 시간대가 있어 이 화면에서 고칠 수 없습니다.</p>
      </div>
    )
  }

  const toggleDay = (day: number) =>
    onChange({
      days: schedule.days.includes(day) ? schedule.days.filter((d) => d !== day) : [...schedule.days, day],
    })

  return (
    <fieldset className="mt-4" aria-describedby={error != null ? errorId : undefined}>
      <div className="mb-1.5 flex items-center justify-between">
        <legend className="text-xs text-faint">시간대 (Asia/Seoul)</legend>
        <label htmlFor={alwaysId} className="flex cursor-pointer items-center gap-1.5 text-xs text-mute">
          <input
            id={alwaysId}
            type="checkbox"
            checked={schedule.always}
            onChange={(e) => onChange({ always: e.target.checked })}
            className="size-3.5 accent-ivory"
          />
          항상 판정
        </label>
      </div>

      {!schedule.always && (
        <>
          <div role="group" aria-label="요일" className="flex gap-1">
            {WEEKDAYS.map(({ day, label }) => {
              const on = schedule.days.includes(day)
              return (
                <button
                  key={day}
                  type="button"
                  aria-pressed={on}
                  onClick={() => toggleDay(day)}
                  className={`h-7 w-8 rounded-md text-[13px] font-bold ${on ? 'bg-line text-ivory' : 'text-faint hover:text-mute'}`}
                >
                  {label}
                </button>
              )
            })}
          </div>
          <div className="mt-2 flex items-center gap-2">
            <input
              aria-label="시작 시각"
              type="text"
              inputMode="numeric"
              maxLength={5}
              placeholder="22:00"
              value={schedule.start}
              onChange={(e) => onChange({ start: e.target.value })}
              aria-invalid={error != null}
              className={inputClass(error != null)}
            />
            <span aria-hidden className="text-faint">
              ~
            </span>
            <input
              aria-label="끝 시각"
              type="text"
              inputMode="numeric"
              maxLength={5}
              placeholder="07:00"
              value={schedule.end}
              onChange={(e) => onChange({ end: e.target.value })}
              aria-invalid={error != null}
              className={inputClass(error != null)}
            />
            <span className={`w-12 shrink-0 text-xs ${isOvernight(schedule.start, schedule.end) ? 'text-mute' : 'invisible'}`}>
              다음 날
            </span>
          </div>
        </>
      )}
      <FieldError id={errorId} message={error} />
    </fieldset>
  )
}

export default ScheduleEditor
