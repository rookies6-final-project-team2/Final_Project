import { chipBaseClass, toneChipClass, typeLabel } from '../../lib/eventDisplay.ts'
import { ruleErrorPath, type DraftErrors, type RuleDraft } from '../../lib/roiDraft.ts'
import { isKnownRuleType, RULE_FIELDS, type RuleFieldKey } from '../../lib/roiRules.ts'
import type { ScheduleDraft } from '../../lib/roiSchedule.ts'
import { ruleSummary } from '../../lib/roiSummary.ts'
import { SecondsField } from './RoiFormControls.tsx'
import ScheduleEditor from './ScheduleEditor.tsx'

interface RuleCardProps {
  roiKey: string
  rule: RuleDraft
  /** 삭제할 수 있는지 (화면 전체의 쓰러짐 규칙은 삭제 불가) */
  removable: boolean
  errors: DraftErrors
  onValueChange: (field: RuleFieldKey, text: string) => void
  onScheduleChange: (patch: Partial<ScheduleDraft>) => void
  onRemove: () => void
}

/** 배회 체류 시간 범위 안내 (API 설계서 6장 R-02, Figma 요약 "(10초~10분)") */
const FIELD_HINT: Partial<Record<RuleFieldKey, string>> = { dwell_ms: '10초~10분' }

// 규칙 카드 (화면설계서 W-04 #7 "유형 칩, 기준값, 요일·시간대, 삭제", Figma 디자인 v0.3)
// - 침입 칩만 빨강(W-01·W-02 종류 글자와 같은 규칙), 나머지는 회색
// - 쓰러짐 입력칸은 빈칸이면 키를 보내지 않는다. 문서상 엔진 기본값을 쓴다(판정 정의서 3.2·6.4, MQTT 규격서 3.4. 엔진 확인은 lib/roiRules.ts TODO)
// - 모르는 유형은 요약만 보여 주고 받은 그대로 저장한다
function RuleCard({ roiKey, rule, removable, errors, onValueChange, onScheduleChange, onRemove }: RuleCardProps) {
  const fields = isKnownRuleType(rule.type) ? RULE_FIELDS[rule.type] : null
  const idBase = `roi-${roiKey}-${rule.key}`
  const tone = rule.type === 'intrusion' ? 'red' : 'gray'

  return (
    <div className="rounded-lg border border-line2 bg-raised/40 p-3">
      <div className="flex items-center justify-between">
        <span className={`${chipBaseClass} ${toneChipClass[tone]}`}>{typeLabel(rule.type)}</span>
        {removable && (
          <button type="button" onClick={onRemove} className="text-xs text-mute hover:text-ivory">
            삭제
          </button>
        )}
      </div>

      {fields != null ? (
        <>
          <div className="mt-3 grid grid-cols-2 gap-2">
            {fields.map((field) => (
              <SecondsField
                key={field.key}
                id={`${idBase}-${field.key}`}
                label={field.label}
                hint={FIELD_HINT[field.key]}
                value={rule.values[field.key] ?? ''}
                placeholder={field.optional ? '엔진 기본값' : undefined}
                onChange={(text) => onValueChange(field.key, text)}
                error={errors[ruleErrorPath(roiKey, rule.key, field.key)]}
              />
            ))}
          </div>
          <ScheduleEditor
            id={`${idBase}-schedule`}
            schedule={rule.schedule}
            onChange={onScheduleChange}
            error={errors[ruleErrorPath(roiKey, rule.key, 'schedule')]}
          />
        </>
      ) : (
        // TODO(임시 문구, #185): 모르는 규칙 유형의 표시는 문서에 없다
        <p className="mt-2 text-[13px] text-mute">{ruleSummary(rule)}. 받은 값 그대로 저장합니다.</p>
      )}
    </div>
  )
}

export default RuleCard
