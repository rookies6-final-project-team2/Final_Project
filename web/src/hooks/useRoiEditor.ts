import { useState } from 'react'
import {
  configToDraft,
  isDraftDirty,
  ruleToDraft,
  type ConfigDraft,
  type RoiDraft,
  type RuleDraft,
} from '../lib/roiDraft.ts'
import { defaultRule, ROI_FULL_ID, type KnownRuleType, type RuleFieldKey } from '../lib/roiRules.ts'
import type { ScheduleDraft } from '../lib/roiSchedule.ts'
import type { RoiConfig } from '../types/roi.ts'

/** 처음 고를 ROI: 화면 전체가 아닌 첫 ROI, 없으면 화면 전체 */
function defaultSelection(draft: ConfigDraft): string | null {
  return (draft.rois.find((roi) => roi.roi_id !== ROI_FULL_ID) ?? draft.rois[0])?.key ?? null
}

function mapRoi(draft: ConfigDraft, roiKey: string, fn: (roi: RoiDraft) => RoiDraft): ConfigDraft {
  return { ...draft, rois: draft.rois.map((roi) => (roi.key === roiKey ? fn(roi) : roi)) }
}

function mapRule(roi: RoiDraft, ruleKey: string, fn: (rule: RuleDraft) => RuleDraft): RoiDraft {
  return { ...roi, rules: roi.rules.map((rule) => (rule.key === ruleKey ? fn(rule) : rule)) }
}

/**
 * W-04 편집 상태 (화면설계서 W-04 #3·#7~#10)
 * - 서버 설정(R-01 캐시)을 편집 상태로 바꿔 들고 있고, 저장 안 한 변경이 있으면 새 서버 값으로 덮지 않는다(창 포커스 재조회 등)
 * - 저장 성공·409 뒤에는 reloadFromServer로 다음 서버 값을 받아 편집 상태를 바꾼다(409는 "최신 설정을 불러옵니다")
 * - onEdit: 사용자가 값을 고칠 때마다 부른다(저장 결과 안내 지우기 등)
 * 그리기·꼭짓점 편집·되돌리기는 3단계에서 붙인다
 */
export function useRoiEditor(config: RoiConfig | undefined, onEdit?: () => void) {
  const [base, setBase] = useState<RoiConfig | null>(null)
  const [saved, setSaved] = useState<ConfigDraft | null>(null)
  const [draft, setDraft] = useState<ConfigDraft | null>(null)
  const [selectedKey, setSelectedKey] = useState<string | null>(null)
  const [reloadRequested, setReloadRequested] = useState(false)

  const dirty = draft != null && saved != null && isDraftDirty(draft, saved)

  // 서버 값이 바뀌면 렌더 중에 편집 상태를 맞춘다 (저장 안 한 변경이 있으면 요청이 있을 때만)
  if (config != null && config !== base && (!dirty || reloadRequested)) {
    const next = configToDraft(config)
    setBase(config)
    setSaved(next)
    setDraft(next)
    setReloadRequested(false)
    setSelectedKey((prev) => (next.rois.some((roi) => roi.key === prev) ? prev : defaultSelection(next)))
  }

  const edit = (fn: (draft: ConfigDraft) => ConfigDraft) => {
    setDraft((prev) => (prev == null ? prev : fn(prev)))
    onEdit?.()
  }

  return {
    draft,
    saved,
    dirty,
    selectedKey,
    select: (roiKey: string) => setSelectedKey(roiKey),
    setName: (roiKey: string, name: string) => edit((d) => mapRoi(d, roiKey, (roi) => ({ ...roi, name }))),
    setEnabled: (roiKey: string, enabled: boolean) =>
      edit((d) => mapRoi(d, roiKey, (roi) => ({ ...roi, enabled }))),
    setRuleValue: (roiKey: string, ruleKey: string, field: RuleFieldKey, text: string) =>
      edit((d) =>
        mapRoi(d, roiKey, (roi) =>
          mapRule(roi, ruleKey, (rule) => ({ ...rule, values: { ...rule.values, [field]: text } })),
        ),
      ),
    setSchedule: (roiKey: string, ruleKey: string, patch: Partial<ScheduleDraft>) =>
      edit((d) =>
        mapRoi(d, roiKey, (roi) =>
          mapRule(roi, ruleKey, (rule) => ({ ...rule, schedule: { ...rule.schedule, ...patch } })),
        ),
      ),
    addRule: (roiKey: string, type: KnownRuleType) =>
      edit((d) => mapRoi(d, roiKey, (roi) => ({ ...roi, rules: [...roi.rules, ruleToDraft(defaultRule(type))] }))),
    removeRule: (roiKey: string, ruleKey: string) =>
      edit((d) => mapRoi(d, roiKey, (roi) => ({ ...roi, rules: roi.rules.filter((rule) => rule.key !== ruleKey) }))),
    /** [변경 취소]: 마지막으로 불러온 서버 값으로 되돌린다 */
    discard: () => {
      setDraft(saved)
      onEdit?.()
    },
    /** 다음 서버 값으로 편집 상태를 바꾼다 (저장 성공, 409) */
    reloadFromServer: () => setReloadRequested(true),
  }
}

export type RoiEditor = ReturnType<typeof useRoiEditor>
