// W-04 규칙 유형별 입력칸 정의 (화면설계서 W-04 #7, 이벤트 판정 정의서 6.0~6.4)
// 화면은 초, API는 밀리초 (화면설계서 W-04 "시간 단위")
import type { RoiRule, RoiSchedule } from '../types/roi.ts'

export type KnownRuleType = 'intrusion' | 'loitering' | 'leaving' | 'fall'

/** [+ 규칙 추가] 순서 (Figma 디자인 v0.3 "침입 · 배회 · 이탈 · 쓰러짐") */
export const RULE_TYPES: readonly KnownRuleType[] = ['intrusion', 'loitering', 'leaving', 'fall']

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
  /**
   * 빈칸을 허용한다. 빈칸이면 키를 보내지 않는다. 문서상 엔진 기본값을 쓴다(판정 정의서 3.2, MQTT 규격서 3.4)
   * TODO(팀 확인, #185): 엔진에 쓰러짐 기본값이 없어 aspect_ratio_min·hold_ms·clear_ms가 빠지면 ROI 설정 전체가 무효가 된다. 엔진이 기본값을 둘지, 백엔드가 config/roi 발행 때 채울지 확인 필요
   * 쓰러짐은 기준값이 실험 후 확정이라 백엔드 시드에 키가 없다(판정 정의서 6.4)
   */
  optional?: boolean
}

/**
 * 유형별 입력칸. 기본값은 판정 정의서 6.1~6.4 기준값(쓰러짐은 실험 후 확정이라 빈칸)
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
    { key: 'hold_ms', label: '누운 자세 유지 시간', defaultMs: null, optional: true },
    { key: 'clear_ms', label: '종료 판정 시간', defaultMs: null, optional: true },
  ],
}

/** 이탈의 선행 이벤트 종류. 화면에 내지 않고 고정값으로 보낸다(판정 정의서 6.3) */
export const LEAVING_REQUIRES = 'intrusion'

/** 화면 전체 ROI의 roi_id. 카메라 등록 때 백엔드가 쓰러짐 규칙과 함께 만든다(API 설계서 6장) */
export const ROI_FULL_ID = 'roi-full'

/** 판정 시간대 시간대(tz). 화면은 Asia/Seoul만 쓴다(API 설계서 2.2) */
export const SCHEDULE_TZ = 'Asia/Seoul'

/**
 * R-01 common이 null(저장 전)일 때 R-02로 보낼 공통 설정(판정 정의서 6.0 기준값)
 * W-04는 공통 설정을 화면에 두지 않는다(2026-12-17 팀 결정)
 */
export const DEFAULT_COMMON = { track_lost_ms: 1500, cooldown_ms: 10000 }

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
  rule.schedule = defaultSchedule(type)
  return rule
}
