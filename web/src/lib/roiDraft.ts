// W-04 편집 상태 (화면설계서 W-04, API 설계서 6장 R-01·R-02)
// - R-01 응답 → 편집 상태: 시간은 초 문자열로 바꿔 입력칸 그대로 들고 있다
// - 편집 상태 → R-02 요청: 초 × 1000을 반올림해 밀리초로, 좌표는 0~1로 자르고 소수 4자리
// - 변경 감지: 두 편집 상태를 같은 방식으로 정리해 비교한다(1.50초와 1.5초는 같음)
// - 화면 검증: 오류는 입력칸 경로별 문구로 돌려준다
// 카메라 공통(common)은 화면에 두지 않는다(2026-12-17 팀 결정). 불러온 값을 그대로 보내고, 저장 전(null)이면 기본값을 보낸다
import type { Roi, RoiCommon, RoiConfig, RoiPoint, RoiRule, RoiSaveRequest } from '../types/roi.ts'
import {
  ADDABLE_RULE_GROUPS,
  DEFAULT_COMMON,
  FALL_ASPECT_RATIO_MIN,
  LEAVING_REQUIRES,
  ROI_FULL_ID,
  RULE_FIELDS,
  hasSchedule,
  isKnownRuleType,
  type RuleFieldKey,
} from './roiRules.ts'
import { draftToSchedule, scheduleToDraft, validateSchedule, type ScheduleDraft } from './roiSchedule.ts'

export interface RuleDraft {
  /** 화면 안에서만 쓰는 키 (같은 ROI에서 유일) */
  key: string
  type: string
  /** 시간 입력칸 값(초, 입력한 글자 그대로) */
  values: Partial<Record<RuleFieldKey, string>>
  schedule: ScheduleDraft
  /** 받은 규칙 원본. 화면에 없는 키(aspect_ratio_min 등)와 모르는 유형을 그대로 보내려고 둔다 */
  original: RoiRule
}

export interface RoiDraft {
  /** 화면 안에서만 쓰는 키. 저장한 ROI는 roi_id, 새로 그린 ROI는 roi_id와 같게 만든다 */
  key: string
  roi_id: string
  name: string
  polygon: RoiPoint[]
  enabled: boolean
  rules: RuleDraft[]
}

export interface ConfigDraft {
  camera_id: string
  /** 편집 기준 버전(R-02 config_version). 저장 전이면 null */
  baseVersion: number | null
  /** 불러온 공통 설정. 화면에서 고치지 않는다 */
  common: RoiCommon | null
  rois: RoiDraft[]
}

/** 입력칸 경로 → 오류 문구. 경로는 roiErrorPath·ruleErrorPath로 만든다 */
export type DraftErrors = Record<string, string>

export function roiErrorPath(roiKey: string, field: 'name' | 'polygon' | 'rules'): string {
  return `${roiKey}/${field}`
}

export function ruleErrorPath(roiKey: string, ruleKey: string, field: RuleFieldKey | 'schedule'): string {
  return `${roiKey}/${ruleKey}/${field}`
}

/** 밀리초 → 초 문자열 (1500 → "1.5"). 값이 없으면 빈칸 */
export function msToSecText(ms: unknown): string {
  return typeof ms === 'number' && Number.isFinite(ms) ? String(ms / 1000) : ''
}

/** 초 문자열 → 밀리초 정수. 빈칸·숫자가 아님이면 null */
export function secTextToMs(text: string | undefined): number | null {
  if (text == null || text.trim() === '') return null
  const sec = Number(text.trim())
  return Number.isFinite(sec) ? Math.round(sec * 1000) : null
}

/** 0~1로 자르고 소수 4자리로 반올림 (bbox·ROI 좌표, API 설계서 2.2) */
export function normalizePoint([x, y]: readonly [number, number]): RoiPoint {
  const fix = (v: number) => Math.round(Math.min(1, Math.max(0, v)) * 10000) / 10000
  return [fix(x), fix(y)]
}

/** 저장할 좌표(소수 4자리) 기준으로 넓이가 0인지. 점이 한 줄이거나 넓이가 서로 상쇄되면 R-02가 400으로 거부한다 */
export function hasZeroArea(polygon: readonly RoiPoint[]): boolean {
  // 소수 오차가 없게 10000배 정수로 계산 (신발끈 공식)
  const points = polygon.map((p) => normalizePoint(p).map((v) => Math.round(v * 10000)))
  const twiceArea = points.reduce((sum, [x1, y1], i) => {
    const [x2, y2] = points[(i + 1) % points.length]
    return sum + x1 * y2 - x2 * y1
  }, 0)
  return twiceArea === 0
}

/**
 * 한 카드에 함께 보일 규칙끼리 묶는다(침입·이탈). 묶음은 먼저 나온 규칙 자리에 둔다
 * 묶음 중 하나만 저장된 ROI는 그 규칙만 있는 카드가 된다
 */
export function groupRules(rules: readonly RuleDraft[]): RuleDraft[][] {
  const groups: RuleDraft[][] = []
  const placed = new Set<RuleDraft>()
  for (const rule of rules) {
    if (placed.has(rule)) continue
    const types = ADDABLE_RULE_GROUPS.find((group) => group.some((type) => type === rule.type))
    const group = types?.flatMap((type) => rules.filter((r) => r.type === type)) ?? [rule]
    group.forEach((r) => placed.add(r))
    groups.push(group)
  }
  return groups
}

export function isRoiFull(roi: Pick<RoiDraft, 'roi_id'>): boolean {
  return roi.roi_id === ROI_FULL_ID
}

const ID_CHARS = 'abcdefghijklmnopqrstuvwxyz0123456789'

/**
 * 새 ROI의 roi_id. `roi-` + 소문자·숫자 8자(API 설계서 2.1 형식 [a-z0-9-]+)
 * TODO(팀 확인, #185): 새 ROI의 roi_id를 누가 만드는지 API 설계서에 없다. 웹이 만들어 R-02로 보낸다
 */
export function newRoiId(existing: readonly string[]): string {
  for (;;) {
    let suffix = ''
    for (let i = 0; i < 8; i++) suffix += ID_CHARS[Math.floor(Math.random() * ID_CHARS.length)]
    const id = `roi-${suffix}`
    if (!existing.includes(id)) return id
  }
}

let ruleKeySeq = 0
/** 규칙 화면 키 */
export function newRuleKey(): string {
  ruleKeySeq += 1
  return `rule-${ruleKeySeq}`
}

/**
 * R-01 규칙 → 편집 상태
 * 쓰러짐은 hold_ms·clear_ms가 없으면 임시 기본값으로 채워 보인다(판정 정의서 6.4, 12/17 결정)
 * 저장한 기준값도 같은 함수로 만들므로, 채운 것만으로는 "저장하지 않은 변경"이 되지 않는다
 */
export function ruleToDraft(rule: RoiRule): RuleDraft {
  const values: Partial<Record<RuleFieldKey, string>> = {}
  if (isKnownRuleType(rule.type)) {
    for (const field of RULE_FIELDS[rule.type]) {
      const value = rule[field.key]
      values[field.key] =
        value == null && rule.type === 'fall' ? msToSecText(field.defaultMs) : msToSecText(value)
    }
  }
  const schedule = scheduleToDraft(hasSchedule(rule.type) ? rule.schedule : null)
  return { key: newRuleKey(), type: rule.type, values, schedule, original: rule }
}

function roiToDraft(roi: Roi): RoiDraft {
  return {
    key: roi.roi_id,
    roi_id: roi.roi_id,
    name: roi.name,
    polygon: roi.polygon.map((p) => [p[0], p[1]] as RoiPoint),
    enabled: roi.enabled,
    rules: roi.rules.map(ruleToDraft),
  }
}

/** R-01 응답 → 편집 상태 */
export function configToDraft(config: RoiConfig): ConfigDraft {
  return {
    camera_id: config.camera_id,
    baseVersion: config.config_version,
    common: config.common,
    rois: config.rois.map(roiToDraft),
  }
}

/**
 * 규칙 편집 값 → R-02 규칙
 * - 모르는 유형은 받은 그대로
 * - 화면에 없는 키(aspect_ratio_min 등)는 원본 값을 유지
 * - 쓰러짐 aspect_ratio_min이 없으면 임시 기본값 1.2를 넣는다(판정 정의서 6.4, 12/17 결정)
 * 검증하지 않은 값은 숫자가 아니면 키를 빼므로, 저장 전에 validateDraft를 먼저 거친다
 */
export function draftToRule(draft: RuleDraft): RoiRule {
  if (!isKnownRuleType(draft.type)) return draft.original
  const rule: RoiRule = { ...draft.original, type: draft.type }
  for (const field of RULE_FIELDS[draft.type]) {
    const ms = secTextToMs(draft.values[field.key])
    if (ms == null) delete rule[field.key]
    else rule[field.key] = ms
  }
  if (draft.type === 'leaving') rule.requires = draft.original.requires ?? LEAVING_REQUIRES
  if (draft.type === 'fall') rule.aspect_ratio_min = draft.original.aspect_ratio_min ?? FALL_ASPECT_RATIO_MIN
  rule.schedule = draftToSchedule(draft.schedule)
  return rule
}

function draftToRoi(draft: RoiDraft): Roi {
  return {
    roi_id: draft.roi_id,
    name: draft.name.trim(),
    polygon: draft.polygon.map(normalizePoint),
    enabled: draft.enabled,
    rules: draft.rules.map(draftToRule),
  }
}

/** 보낼 공통 설정. 불러온 값을 그대로 쓰고, 없는 값만 판정 정의서 기본값으로 채운다 */
function commonToSend(common: RoiCommon | null): RoiSaveRequest['common'] {
  return {
    ...common,
    track_lost_ms: common?.track_lost_ms ?? DEFAULT_COMMON.track_lost_ms,
    cooldown_ms: common?.cooldown_ms ?? DEFAULT_COMMON.cooldown_ms,
  }
}

/** 편집 상태 → R-02 요청 */
export function draftToSaveRequest(draft: ConfigDraft): RoiSaveRequest {
  return {
    config_version: draft.baseVersion,
    common: commonToSend(draft.common),
    rois: draft.rois.map(draftToRoi),
  }
}

/**
 * 비교용 문자열. 숫자로 읽을 수 있는 입력은 밀리초로, 그렇지 않은 입력은 글자 그대로 넣는다
 * (잘못 입력한 값도 "바뀜"으로 보이게 한다)
 */
function comparable(draft: ConfigDraft): string {
  return JSON.stringify({
    rois: draft.rois.map((roi) => ({
      roi_id: roi.roi_id,
      name: roi.name.trim(),
      polygon: roi.polygon.map(normalizePoint),
      enabled: roi.enabled,
      rules: roi.rules.map((rule) => ({
        rule: draftToRule(rule),
        raw: Object.fromEntries(
          Object.entries(rule.values).map(([k, v]) => [k, secTextToMs(v) ?? (v ?? '').trim()]),
        ),
      })),
    })),
  })
}

/** 범위 안내용 초 → "10초", "10분" */
function secRangeLabel(sec: number | undefined): string {
  if (sec == null) return ''
  return sec >= 60 && sec % 60 === 0 ? `${sec / 60}분` : `${sec}초`
}

/** 저장 안 한 변경이 있는지 */
export function isDraftDirty(draft: ConfigDraft, saved: ConfigDraft): boolean {
  return comparable(draft) !== comparable(saved)
}

/**
 * 화면 검증. 오류가 없으면 빈 객체
 * 서버도 배회 체류 시간을 검증하지만(400), 어느 칸인지 알 수 있게 화면에서 먼저 막는다(화면설계서 W-04 #9)
 * TODO(임시 문구, #185): 배회 체류 시간·꼭짓점 안내 말고는 입력 오류 문구가 화면설계서에 없다
 */
export function validateDraft(draft: ConfigDraft): DraftErrors {
  const errors: DraftErrors = {}
  const names = new Map<string, number>()
  for (const roi of draft.rois) {
    const name = roi.name.trim()
    if (name !== '') names.set(name, (names.get(name) ?? 0) + 1)
  }

  for (const roi of draft.rois) {
    const name = roi.name.trim()
    if (name === '') errors[roiErrorPath(roi.key, 'name')] = '이름을 입력하십시오.'
    else if ((names.get(name) ?? 0) > 1) errors[roiErrorPath(roi.key, 'name')] = '같은 이름의 구역이 있습니다.'
    // 화면설계서 7장 "ROI 안내" 문구
    if (roi.polygon.length < 3) {
      errors[roiErrorPath(roi.key, 'polygon')] = '꼭짓점 3개 이상으로 구역을 그리십시오.'
    } else if (hasZeroArea(roi.polygon)) {
      // TODO(임시 문구, #263): 화면설계서에 없는 문구
      errors[roiErrorPath(roi.key, 'polygon')] = '구역의 넓이가 없습니다. 꼭짓점 위치를 옮기십시오.'
    }
    // 규칙이 없는 ROI는 판정하지 않으므로 저장하지 않는다 (2026-12-17 결정). 화면 전체는 쓰러짐 규칙이 고정이라 해당 없음
    // TODO(임시 문구, #185): 화면설계서에 없는 문구
    if (roi.rules.length === 0 && !isRoiFull(roi)) {
      errors[roiErrorPath(roi.key, 'rules')] = '규칙을 하나 이상 추가하십시오.'
    }

    for (const rule of roi.rules) {
      if (!isKnownRuleType(rule.type)) continue
      for (const field of RULE_FIELDS[rule.type]) {
        const text = rule.values[field.key]?.trim() ?? ''
        const path = ruleErrorPath(roi.key, rule.key, field.key)
        if (text === '') {
          errors[path] = '값을 입력하십시오.'
          continue
        }
        const sec = Number(text)
        // 0.0004초처럼 반올림하면 0밀리초가 되는 값도 막는다 (R-02는 1밀리초 이상만 받는다)
        if (!Number.isFinite(sec) || (secTextToMs(text) ?? 0) <= 0) {
          errors[path] = '0보다 큰 숫자를 입력하십시오.'
        } else if (
          (field.minSec != null && sec < field.minSec) ||
          (field.maxSec != null && sec > field.maxSec)
        ) {
          // 배회 체류 시간 10초~10분 (API 설계서 6장 R-02)
          errors[path] = `${secRangeLabel(field.minSec)}~${secRangeLabel(field.maxSec)} 사이로 입력하십시오.`
        }
      }
      const scheduleError = validateSchedule(rule.schedule)
      if (scheduleError != null) errors[ruleErrorPath(roi.key, rule.key, 'schedule')] = scheduleError
    }
  }
  return errors
}
