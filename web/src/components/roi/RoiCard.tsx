import { useState } from 'react'
import { groupRules, isRoiFull, roiErrorPath, type DraftErrors, type RoiDraft } from '../../lib/roiDraft.ts'
import { ADDABLE_RULE_GROUPS, type KnownRuleType, type RuleFieldKey } from '../../lib/roiRules.ts'
import type { ScheduleDraft } from '../../lib/roiSchedule.ts'
import { ruleSummary } from '../../lib/roiSummary.ts'
import { typeLabel } from '../../lib/eventDisplay.ts'
import { FieldError, Toggle } from './RoiFormControls.tsx'
import RuleCard from './RuleCard.tsx'

export interface RoiCardActions {
  select: (roiKey: string) => void
  setName: (roiKey: string, name: string) => void
  setEnabled: (roiKey: string, enabled: boolean) => void
  setRuleValue: (roiKey: string, ruleKey: string, field: RuleFieldKey, text: string) => void
  setSchedule: (roiKey: string, ruleKey: string, patch: Partial<ScheduleDraft>) => void
  addRules: (roiKey: string, types: readonly KnownRuleType[]) => void
  removeRules: (roiKey: string, ruleKeys: readonly string[]) => void
}

interface RoiCardProps {
  roi: RoiDraft
  expanded: boolean
  /** 화면에 보일 입력 오류 ([저장]을 누른 뒤에만 채운다) */
  errors: DraftErrors
  actions: RoiCardActions
}

const cardBase = 'rounded-xl border bg-panel p-4'

// ROI 카드 (화면설계서 W-04 #7·#8, Figma 디자인 v0.3 "W-04_ROI설정")
// - 고른 ROI만 펼침(밝은 테두리): 이름 입력, 사용 토글, 규칙 카드, [+ 규칙 추가]
// - 나머지는 이름·토글과 규칙 한 줄 요약. 카드를 누르면 그 ROI를 고른다
// - 화면 전체(roi-full): 이름 대신 "화면 전체 고정 구역", 쓰러짐 규칙 삭제·다른 규칙 추가 불가 (2026-12-17 결정)
function RoiCard({ roi, expanded, errors, actions }: RoiCardProps) {
  const full = isRoiFull(roi)
  const nameError = errors[roiErrorPath(roi.key, 'name')]
  const polygonError = errors[roiErrorPath(roi.key, 'polygon')]
  const rulesError = errors[roiErrorPath(roi.key, 'rules')]
  const hasError = Object.keys(errors).some((path) => path.startsWith(`${roi.key}/`))
  const displayName = roi.name.trim() || '이름 없음'

  if (!expanded) {
    return (
      <section
        aria-label={displayName}
        onClick={() => actions.select(roi.key)}
        className={`${cardBase} cursor-pointer border-line hover:border-line2`}
      >
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => actions.select(roi.key)}
            className={`min-w-0 truncate text-left text-sm font-bold ${roi.enabled ? 'text-ivory' : 'text-mute'}`}
          >
            {full ? '화면 전체' : displayName}
          </button>
          {full && <span className="shrink-0 text-[13px] text-faint">고정 구역</span>}
          <span className="ml-auto" />
          <Toggle checked={roi.enabled} onChange={(v) => actions.setEnabled(roi.key, v)} label={`${displayName} 사용`} />
        </div>
        <ul className="mt-3 space-y-1 text-[13px] leading-5 text-mute">
          {roi.rules.length === 0 ? (
            <li className="text-faint">규칙이 없습니다.</li>
          ) : (
            groupRules(roi.rules).flat().map((rule) => <li key={rule.key}>{ruleSummary(rule)}</li>)
          )}
        </ul>
        {hasError && <p className="mt-2 text-xs text-type-alert">입력값을 확인하십시오.</p>}
      </section>
    )
  }

  const nameId = `roi-${roi.key}-name`
  return (
    <section aria-label={displayName} className={`${cardBase} border-ivory`}>
      <div className="flex items-center gap-2">
        {full ? (
          <h3 className="text-sm font-bold">
            화면 전체 <span className="ml-1 text-[13px] font-normal text-faint">고정 구역</span>
          </h3>
        ) : (
          <input
            id={nameId}
            aria-label="ROI 이름"
            value={roi.name}
            onChange={(e) => actions.setName(roi.key, e.target.value)}
            aria-invalid={nameError != null}
            aria-describedby={nameError != null ? `${nameId}-error` : undefined}
            className={`h-7 min-w-0 flex-1 rounded-md border bg-transparent px-1.5 -ml-1.5 text-sm font-bold text-ivory focus:outline-none ${
              nameError != null ? 'border-red' : 'border-transparent hover:border-line2 focus:border-mute'
            }`}
          />
        )}
        <span className="ml-auto" />
        <Toggle checked={roi.enabled} onChange={(v) => actions.setEnabled(roi.key, v)} label={`${displayName} 사용`} />
      </div>
      <FieldError id={`${nameId}-error`} message={nameError} />
      <FieldError id={`roi-${roi.key}-polygon-error`} message={polygonError} />

      <div className="mt-4 space-y-3">
        {groupRules(roi.rules).map((rules) => (
          <RuleCard
            key={rules[0].key}
            roiKey={roi.key}
            rules={rules}
            removable={!(full && rules[0].type === 'fall')}
            errors={errors}
            onValueChange={(ruleKey, field, text) => actions.setRuleValue(roi.key, ruleKey, field, text)}
            onScheduleChange={(ruleKey, patch) => actions.setSchedule(roi.key, ruleKey, patch)}
            onRemove={() => actions.removeRules(roi.key, rules.map((rule) => rule.key))}
          />
        ))}
      </div>
      <FieldError id={`${roi.key}-rules-error`} message={rulesError} />

      {!full && (
        <AddRule
          existing={roi.rules.map((rule) => rule.type)}
          onAdd={(types) => actions.addRules(roi.key, types)}
        />
      )}
    </section>
  )
}

interface AddRuleProps {
  existing: readonly string[]
  onAdd: (types: readonly KnownRuleType[]) => void
}

const groupLabel = (types: readonly KnownRuleType[]) => types.map(typeLabel).join(' · ')

/**
 * [+ 규칙 추가]. 누르면 아직 없는 유형 버튼을 보인다. 침입과 이탈은 버튼 하나로 함께 추가한다(같은 ROI에 같은 유형은 하나, 2026-12-17 결정. 쓰러짐은 화면 전체에만 둔다)
 * 새 규칙은 판정 정의서 기본값으로 채운다
 */
function AddRule({ existing, onAdd }: AddRuleProps) {
  const [open, setOpen] = useState(false)
  const available = ADDABLE_RULE_GROUPS.map((types) => types.filter((type) => !existing.includes(type))).filter(
    (types) => types.length > 0,
  )

  if (!open) {
    return (
      <button
        type="button"
        disabled={available.length === 0}
        onClick={() => setOpen(true)}
        className="mt-4 text-[13px] font-bold text-ivory hover:text-mute disabled:cursor-not-allowed disabled:text-faint"
      >
        + 규칙 추가 ({ADDABLE_RULE_GROUPS.map(groupLabel).join(' / ')})
      </button>
    )
  }

  return (
    <div role="group" aria-label="추가할 규칙" className="mt-4 flex flex-wrap items-center gap-2">
      {available.map((types) => (
        <button
          key={types[0]}
          type="button"
          onClick={() => {
            onAdd(types)
            setOpen(false)
          }}
          className="h-7 rounded-full border border-line2 px-3 text-[13px] font-bold text-ivory hover:bg-line"
        >
          {groupLabel(types)}
        </button>
      ))}
      <button type="button" onClick={() => setOpen(false)} className="h-7 px-2 text-[13px] text-mute hover:text-ivory">
        취소
      </button>
    </div>
  )
}

export default RoiCard
