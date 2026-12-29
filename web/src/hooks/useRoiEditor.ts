import { useRef, useState } from 'react'
import {
  configToDraft,
  isDraftDirty,
  isRoiFull,
  newRoiId,
  normalizePoint,
  ruleToDraft,
  type ConfigDraft,
  type RoiDraft,
  type RuleDraft,
} from '../lib/roiDraft.ts'
import { defaultRule, ROI_FULL_ID, type KnownRuleType, type RuleFieldKey } from '../lib/roiRules.ts'
import type { ScheduleDraft } from '../lib/roiSchedule.ts'
import type { RoiConfig, RoiPoint } from '../types/roi.ts'

/** 되돌리기 최대 단계 (2026-12-17 결정) */
const MAX_HISTORY = 50

/** 다각형 꼭짓점 최소 개수 (API 설계서 2.2) */
export const MIN_VERTICES = 3

interface Snapshot {
  draft: ConfigDraft
  selectedKey: string | null
}

interface EditOptions {
  /** false면 되돌리기 기록을 남기지 않는다 (끌기 중 이동. 끌기 시작 때 checkpoint로 한 번 남긴다) */
  record?: boolean
  /**
   * 같은 값을 이어서 고칠 때 묶는 이름 (예: 같은 입력칸 타이핑). 직전 기록과 같으면 새로 남기지 않아
   * 글자마다 되돌리기 단계가 생기지 않는다
   */
  group?: string
}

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
 * 새 ROI 기본 이름 "새 구역 n" (같은 카메라 안에서 겹치지 않는 가장 작은 n)
 * TODO(임시 문구, #185): 새 ROI 기본 이름은 문서에 없다
 */
function newRoiName(rois: readonly RoiDraft[]): string {
  const names = new Set(rois.map((roi) => roi.name.trim()))
  for (let n = 1; ; n++) {
    const name = `새 구역 ${n}`
    if (!names.has(name)) return name
  }
}

/**
 * W-04 편집 상태 (화면설계서 W-04 #2·#3·#7~#10)
 * - 서버 설정(R-01 캐시)을 편집 상태로 바꿔 들고 있고, 저장 안 한 변경이 있으면 새 서버 값으로 덮지 않는다(창 포커스 재조회 등)
 * - 저장 성공·409 뒤에는 reloadFromServer로 다음 서버 값을 받아 편집 상태를 바꾼다(409는 "최신 설정을 불러옵니다")
 * - 되돌리기: 편집 상태와 고른 ROI를 최대 50단계 기록한다. 서버 값으로 바꾸거나 [변경 취소]하면 비운다
 * - onEdit: 사용자가 값을 고칠 때마다 부른다(저장 결과 안내 지우기 등)
 */
export function useRoiEditor(config: RoiConfig | undefined, onEdit?: () => void) {
  const [base, setBase] = useState<RoiConfig | null>(null)
  const [saved, setSaved] = useState<ConfigDraft | null>(null)
  const [draft, setDraft] = useState<ConfigDraft | null>(null)
  const [selectedKey, setSelectedKey] = useState<string | null>(null)
  const [reloadRequested, setReloadRequested] = useState(false)
  const [history, setHistory] = useState<Snapshot[]>([])
  // 마지막으로 기록한 묶음 이름 (이벤트 처리 중에만 읽고 쓴다)
  const lastGroup = useRef<string | null>(null)

  const dirty = draft != null && saved != null && isDraftDirty(draft, saved)

  // 서버 값이 바뀌면 렌더 중에 편집 상태를 맞춘다 (저장 안 한 변경이 있으면 요청이 있을 때만)
  if (config != null && config !== base && (!dirty || reloadRequested)) {
    const next = configToDraft(config)
    setBase(config)
    setSaved(next)
    setDraft(next)
    setHistory([])
    setReloadRequested(false)
    setSelectedKey((prev) => (next.rois.some((roi) => roi.key === prev) ? prev : defaultSelection(next)))
  }

  const pushHistory = (group: string | null) => {
    if (draft == null) return
    if (group != null && group === lastGroup.current) return
    lastGroup.current = group
    const snapshot = { draft, selectedKey }
    setHistory((prev) => [...prev, snapshot].slice(-MAX_HISTORY))
  }

  const edit = (fn: (draft: ConfigDraft) => ConfigDraft, options: EditOptions = {}) => {
    if (draft == null) return
    if (options.record !== false) pushHistory(options.group ?? null)
    setDraft((prev) => (prev == null ? prev : fn(prev)))
    onEdit?.()
  }

  const setPolygon = (roiKey: string, fn: (polygon: RoiPoint[]) => RoiPoint[], options?: EditOptions) =>
    edit((d) => mapRoi(d, roiKey, (roi) => ({ ...roi, polygon: fn(roi.polygon) })), options)

  return {
    draft,
    saved,
    dirty,
    selectedKey,
    canUndo: history.length > 0,
    select: (roiKey: string) => setSelectedKey(roiKey),
    setName: (roiKey: string, name: string) =>
      edit((d) => mapRoi(d, roiKey, (roi) => ({ ...roi, name })), { group: `${roiKey}/name` }),
    setEnabled: (roiKey: string, enabled: boolean) =>
      edit((d) => mapRoi(d, roiKey, (roi) => ({ ...roi, enabled }))),
    setRuleValue: (roiKey: string, ruleKey: string, field: RuleFieldKey, text: string) =>
      edit(
        (d) =>
          mapRoi(d, roiKey, (roi) =>
            mapRule(roi, ruleKey, (rule) => ({ ...rule, values: { ...rule.values, [field]: text } })),
          ),
        { group: `${roiKey}/${ruleKey}/${field}` },
      ),
    setSchedule: (roiKey: string, ruleKey: string, patch: Partial<ScheduleDraft>) =>
      edit(
        (d) =>
          mapRoi(d, roiKey, (roi) =>
            mapRule(roi, ruleKey, (rule) => ({ ...rule, schedule: { ...rule.schedule, ...patch } })),
          ),
        // 시각 입력은 글자마다 묶고, 요일·항상 적용은 누를 때마다 기록한다
        { group: 'start' in patch || 'end' in patch ? `${roiKey}/${ruleKey}/time` : undefined },
      ),
    addRules: (roiKey: string, types: readonly KnownRuleType[]) => {
      const added = types.map((type) => ruleToDraft(defaultRule(type)))
      edit((d) => mapRoi(d, roiKey, (roi) => ({ ...roi, rules: [...roi.rules, ...added] })))
    },
    removeRules: (roiKey: string, ruleKeys: readonly string[]) =>
      edit((d) => mapRoi(d, roiKey, (roi) => ({ ...roi, rules: roi.rules.filter((rule) => !ruleKeys.includes(rule.key)) }))),

    /** [새 ROI 그리기] 완료: 새 ROI를 만들고 고른다. 규칙은 비어 있고 [+ 규칙 추가]로 넣는다 */
    addRoi: (polygon: readonly RoiPoint[]) => {
      if (draft == null) return
      const roiId = newRoiId(draft.rois.map((roi) => roi.roi_id))
      const roi: RoiDraft = {
        key: roiId,
        roi_id: roiId,
        name: newRoiName(draft.rois),
        polygon: polygon.map(normalizePoint),
        enabled: true,
        rules: [],
      }
      edit((d) => ({ ...d, rois: [...d.rois.filter((r) => !isRoiFull(r)), roi, ...d.rois.filter(isRoiFull)] }))
      setSelectedKey(roiId)
    },
    /** [ROI 삭제]: 화면 전체는 지우지 않는다 */
    deleteRoi: (roiKey: string) => {
      if (draft == null) return
      const target = draft.rois.find((roi) => roi.key === roiKey)
      if (target == null || isRoiFull(target)) return
      const rest = { ...draft, rois: draft.rois.filter((roi) => roi.key !== roiKey) }
      edit(() => rest)
      setSelectedKey(defaultSelection(rest))
    },
    /** 꼭짓점 끌기 시작: 끌기 전체를 되돌리기 한 단계로 남긴다 */
    checkpoint: () => pushHistory(null),
    moveVertex: (roiKey: string, index: number, point: RoiPoint) =>
      setPolygon(roiKey, (polygon) => polygon.map((p, i) => (i === index ? normalizePoint(point) : p)), {
        record: false,
      }),
    /** 변 가운데 핸들: index 자리에 꼭짓점을 넣는다 (뒤이어 끌면 checkpoint 없이 moveVertex) */
    insertVertex: (roiKey: string, index: number, point: RoiPoint) =>
      setPolygon(roiKey, (polygon) => [...polygon.slice(0, index), normalizePoint(point), ...polygon.slice(index)]),
    /** 꼭짓점 삭제. 3개 이하면 지우지 않고 false */
    removeVertex: (roiKey: string, index: number): boolean => {
      const roi = draft?.rois.find((r) => r.key === roiKey)
      if (roi == null || roi.polygon.length <= MIN_VERTICES) return false
      setPolygon(roiKey, (polygon) => polygon.filter((_, i) => i !== index))
      return true
    },
    /** [되돌리기]·Ctrl+Z */
    undo: () => {
      const last = history.at(-1)
      if (last == null) return
      lastGroup.current = null
      setHistory((prev) => prev.slice(0, -1))
      setDraft(last.draft)
      setSelectedKey(
        last.draft.rois.some((roi) => roi.key === last.selectedKey) ? last.selectedKey : defaultSelection(last.draft),
      )
      onEdit?.()
    },
    /** [변경 취소]: 마지막으로 불러온 서버 값으로 되돌린다 */
    discard: () => {
      setDraft(saved)
      setHistory([])
      lastGroup.current = null
      setSelectedKey((prev) => (saved?.rois.some((roi) => roi.key === prev) ? prev : saved && defaultSelection(saved)))
      onEdit?.()
    },
    /** 다음 서버 값으로 편집 상태를 바꾼다 (저장 성공, 409) */
    reloadFromServer: () => setReloadRequested(true),
  }
}

export type RoiEditor = ReturnType<typeof useRoiEditor>
