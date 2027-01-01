// W-04 규칙 유형별 입력칸 정의 (화면설계서 W-04 #7, 이벤트 판정 정의서 6.0~6.4)
// 화면은 초, API는 밀리초 (화면설계서 W-04 "시간 단위")
import type { RoiRule, RoiSchedule } from '../types/roi.ts'

export type KnownRuleType = 'intrusion' | 'loitering' | 'leaving' | 'fall'

export const RULE_TYPES: readonly KnownRuleType[] = ['intrusion', 'loitering', 'leaving', 'fall']

/**
 * 일반 ROI의 [+ 규칙 추가] 목록과 순서. 한 묶음은 함께 추가하고 한 카드에서 함께 지운다
 * 이탈은 침입한 사람만 판정하므로(판정 정의서 6.3) 침입과 묶는다 (2026-12-29 팀 결정)
 * 쓰러짐은 화면 전체(roi-full)에만 둘 수 있어 뺀다. 일반 ROI에 넣으면 R-02가 400으로 거부한다 (#219)
 */
export const ADDABLE_RULE_GROUPS: readonly (readonly KnownRuleType[])[] = [['intrusion', 'leaving'], ['loitering']]

/** 시간 길이 키 (화면 단위 초) */
export type RuleFieldKey = 'min_ms' | 'clear_ms' | 'dwell_ms' | 'lookback_ms' | 'hold_ms'

export interface RuleFieldDef {
  key: RuleFieldKey
  /** 입력칸 이름 (단위 "(초)"는 화면에서 붙인다) */
  label: string
  /** 새 규칙의 초기값(ms). null이면 빈칸 */
  defaultMs: number | null
  /** 허용 범위(초). 없으면 0보다 크기만 하면 된다 */
  minSec?: number
  maxSec?: number
}

/**
 * 유형별 입력칸. 기본값은 판정 정의서 6.1~6.4 기준값
 * 쓰러짐은 실험 전 임시 기본값(유지 2초, 종료 3초. 판정 정의서 6.4, 12/17 결정)
 * TODO(임시 문구, #185): 침입·배회 말고는 입력칸 이름이 화면설계서·Figma에 없다
 */
export const RULE_FIELDS: Record<KnownRuleType, readonly RuleFieldDef[]> = {
  intrusion: [
    { key: 'min_ms', label: '최소 체류 시간', defaultMs: 1000 },
    { key: 'clear_ms', label: '종료 판정 시간', defaultMs: 2000 },
  ],
  loitering: [
    // 배회 체류 시간은 10초~10분 (API 설계서 6장 R-02, 화면설계서 W-04 #9)
    { key: 'dwell_ms', label: '체류 시간', defaultMs: 30000, minSec: 10, maxSec: 600 },
    { key: 'clear_ms', label: '종료 판정 시간', defaultMs: 3000 },
  ],
  leaving: [{ key: 'lookback_ms', label: '침입 확인 기간', defaultMs: 600000 }],
  fall: [
    { key: 'hold_ms', label: '누운 자세 유지 시간', defaultMs: 2000 },
    { key: 'clear_ms', label: '종료 판정 시간', defaultMs: 3000 },
  ],
}

/** 이탈의 선행 이벤트 종류. 화면에 내지 않고 고정값으로 보낸다(판정 정의서 6.3) */
export const LEAVING_REQUIRES = 'intrusion'

/**
 * 쓰러짐 누운 자세 비율(가로/세로) 기준. 화면에 내지 않고, 불러온 규칙에 없으면 이 값을 넣어 보낸다
 * 실험 전 임시 기본값(판정 정의서 6.4, 12/17 결정). 엔진은 이 키가 없으면 쓰러짐 규칙을 판정하지 않는다
 */
export const FALL_ASPECT_RATIO_MIN = 1.2

/** 화면 전체 ROI의 roi_id. 카메라 등록 때 백엔드가 쓰러짐 규칙과 함께 만든다(API 설계서 6장) */
export const ROI_FULL_ID = 'roi-full'

/** 판정 시간대 시간대(tz). 화면은 Asia/Seoul만 쓴다(API 설계서 2.2) */
export const SCHEDULE_TZ = 'Asia/Seoul'

/**
 * R-01 common이 null(저장 전)일 때 R-02로 보낼 공통 설정(판정 정의서 6.0 기준값)
 * W-04는 공통 설정을 화면에 두지 않는다(2026-12-17 팀 결정)
 */
export const DEFAULT_COMMON = { track_lost_ms: 1500, cooldown_ms: 10000 }

/**
 * 시간대를 정하는 유형인지. 이탈은 침입한 사람만 판정하므로 침입 시간대를 따른다
 * 따로 정하면 시간대가 끝나기 직전에 침입한 사람의 이탈을 놓치므로 늘 항상(null)으로 보낸다 (2026-12-29 결정)
 */
export function hasSchedule(type: string): boolean {
  return type !== 'leaving'
}

export function isKnownRuleType(type: string): type is KnownRuleType {
  return (RULE_TYPES as readonly string[]).includes(type)
}

/** 새 규칙의 시간대. 침입은 판정 정의서 6.1 예시(매일 22:00~07:00), 나머지는 항상 판정 */
function defaultSchedule(type: KnownRuleType): RoiSchedule | null {
  if (type !== 'intrusion') return null
  return { tz: SCHEDULE_TZ, windows: [{ days: [1, 2, 3, 4, 5, 6, 7], start: '22:00', end: '07:00' }] }
}

/** [+ 규칙 추가]로 만드는 규칙. 판정 정의서 기본값으로 채운다 (2026-12-17 결정) */
export function defaultRule(type: KnownRuleType): RoiRule {
  const rule: RoiRule = { type }
  for (const field of RULE_FIELDS[type]) {
    if (field.defaultMs != null) rule[field.key] = field.defaultMs
  }
  if (type === 'leaving') rule.requires = LEAVING_REQUIRES
  if (type === 'fall') rule.aspect_ratio_min = FALL_ASPECT_RATIO_MIN
  rule.schedule = defaultSchedule(type)
  return rule
}
