import { ruleErrorPath, type DraftErrors, type RuleDraft } from '../../lib/roiDraft.ts'
import { hasSchedule, isKnownRuleType, RULE_FIELDS, type RuleFieldKey } from '../../lib/roiRules.ts'
import type { ScheduleDraft } from '../../lib/roiSchedule.ts'
import { typeLabel } from '../../lib/eventDisplay.ts'
import { ruleSummary } from '../../lib/roiSummary.ts'
import EventTypeChip from '../EventTypeChip.tsx'
import { SecondsField } from './RoiFormControls.tsx'
import ScheduleEditor from './ScheduleEditor.tsx'

interface RuleCardProps {
  roiKey: string
  /** 한 카드에 함께 보일 규칙. 침입·이탈만 둘이고 나머지는 하나 (lib/roiDraft.ts groupRules) */
  rules: readonly RuleDraft[]
  /** 삭제할 수 있는지 (화면 전체의 쓰러짐 규칙은 삭제 불가) */
  removable: boolean
  errors: DraftErrors
  onValueChange: (ruleKey: string, field: RuleFieldKey, text: string) => void
  onScheduleChange: (ruleKey: string, patch: Partial<ScheduleDraft>) => void
  onRemove: () => void
}

/** 배회 체류 시간 범위 안내 (API 설계서 6장 R-02, Figma 요약 "(10초~10분)") */
const FIELD_HINT: Partial<Record<RuleFieldKey, string>> = { dwell_ms: '10초~10분' }

// 규칙 카드 (화면설계서 W-04 #7 "유형 칩, 기준값, 요일·시간대, 삭제", Figma 디자인 v0.3)
// - 침입과 이탈은 한 카드에 위아래로 두고 [삭제]로 함께 지운다 (2026-12-29 팀 결정)
// - 침입 칩만 빨강(W-01·W-02 종류 글자와 같은 규칙), 나머지는 회색
// - 쓰러짐 누운 자세 비율(aspect_ratio_min)은 화면에 두지 않는다(판정 정의서 6.4, 12/17 결정. lib/roiDraft.ts에서 채움)
// - 모르는 유형은 요약만 보여 주고 받은 그대로 저장한다
function RuleCard({ roiKey, rules, removable, errors, onValueChange, onScheduleChange, onRemove }: RuleCardProps) {
  return (
    <div className="space-y-4 rounded-lg border border-line2 bg-raised/40 p-3">
      {rules.map((rule, i) => (
        <section
          key={rule.key}
          aria-label={`${typeLabel(rule.type)} 규칙`}
          className={i > 0 ? 'border-t border-line2 pt-4' : undefined}
        >
          <div className="flex items-center justify-between">
            <EventTypeChip type={rule.type} />
            {i === 0 && removable && (
              <button
                type="button"
                onClick={onRemove}
                aria-label={`${rules.map((r) => typeLabel(r.type)).join(' · ')} 규칙 삭제`}
                className="text-xs text-mute hover:text-ivory"
              >
                삭제
              </button>
            )}
          </div>
          <RuleFields
            roiKey={roiKey}
            rule={rule}
            errors={errors}
            onValueChange={(field, text) => onValueChange(rule.key, field, text)}
            onScheduleChange={(patch) => onScheduleChange(rule.key, patch)}
          />
        </section>
      ))}
    </div>
  )
}

interface RuleFieldsProps {
  roiKey: string
  rule: RuleDraft
  errors: DraftErrors
  onValueChange: (field: RuleFieldKey, text: string) => void
  onScheduleChange: (patch: Partial<ScheduleDraft>) => void
}

/** 규칙 하나의 기준값과 시간대 입력 */
function RuleFields({ roiKey, rule, errors, onValueChange, onScheduleChange }: RuleFieldsProps) {
  if (!isKnownRuleType(rule.type)) {
    // TODO(임시 문구, #185): 모르는 규칙 유형의 표시는 문서에 없다
    return <p className="mt-2 text-[13px] text-mute">{ruleSummary(rule)}. 받은 값 그대로 저장합니다.</p>
  }
  const idBase = `roi-${roiKey}-${rule.key}`
  return (
    <>
      <div className="mt-3 grid grid-cols-2 gap-2">
        {RULE_FIELDS[rule.type].map((field) => (
          <SecondsField
            key={field.key}
            id={`${idBase}-${field.key}`}
            label={field.label}
            hint={FIELD_HINT[field.key]}
            value={rule.values[field.key] ?? ''}
            onChange={(text) => onValueChange(field.key, text)}
            error={errors[ruleErrorPath(roiKey, rule.key, field.key)]}
          />
        ))}
      </div>
      {hasSchedule(rule.type) && (
        <ScheduleEditor
          id={`${idBase}-schedule`}
          schedule={rule.schedule}
          onChange={onScheduleChange}
          error={errors[ruleErrorPath(roiKey, rule.key, 'schedule')]}
        />
      )}
    </>
  )
}

export default RuleCard
