// W-04 접힌 ROI 카드의 규칙 한 줄 요약 (Figma 디자인 v0.3 "W-04_ROI설정")
// 예: "배회 · 체류 30초 (10초~10분) · 종료 판정 3초 · 항상", "이탈 · 침입 후 10분 이내 · 항상"
// 편집 중인 값(초 입력 글자)으로 만들어, 고친 내용이 접은 카드에도 바로 보인다
import { typeLabel } from './eventDisplay.ts'
import { secTextToMs, type RuleDraft } from './roiDraft.ts'
import { draftToSchedule, scheduleSummary } from './roiSchedule.ts'

/** 초 입력 → "30초", "10분", "1.5초". 비었거나 잘못된 값이면 null */
function durationLabel(text: string | undefined): string | null {
  const ms = secTextToMs(text)
  if (ms == null || ms <= 0) return null
  const sec = ms / 1000
  return sec >= 60 && sec % 60 === 0 ? `${sec / 60}분` : `${sec}초`
}

function valueOrDash(text: string | undefined): string {
  return durationLabel(text) ?? '—'
}

/**
 * 규칙 요약
 * TODO(임시 문구, #185): 침입 요약과 쓰러짐 종료 판정·엔진 기본값 표기는 Figma에 없다
 */
export function ruleSummary(rule: RuleDraft): string {
  const { values } = rule
  let parts: string[]
  switch (rule.type) {
    case 'intrusion':
      parts = [`최소 체류 ${valueOrDash(values.min_ms)}`, `종료 판정 ${valueOrDash(values.clear_ms)}`]
      break
    case 'loitering':
      parts = [`체류 ${valueOrDash(values.dwell_ms)} (10초~10분)`, `종료 판정 ${valueOrDash(values.clear_ms)}`]
      break
    case 'leaving':
      parts = [`침입 후 ${valueOrDash(values.lookback_ms)} 이내`]
      break
    case 'fall': {
      const hold = durationLabel(values.hold_ms)
      const clear = durationLabel(values.clear_ms)
      parts = [hold != null ? `누운 자세 ${hold} 이상` : '누운 자세 엔진 기본값']
      if (clear != null) parts.push(`종료 판정 ${clear}`)
      break
    }
    default:
      parts = ['이 화면에서 고칠 수 없는 규칙']
  }
  return [typeLabel(rule.type), ...parts, scheduleSummary(draftToSchedule(rule.schedule))].join(' · ')
}
