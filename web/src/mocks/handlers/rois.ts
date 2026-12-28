import { delay, http, HttpResponse } from 'msw'
import type { ApiErrorBody } from '../../types/api.ts'
import { hasZeroArea } from '../../lib/roiDraft.ts'
import { ROI_FULL_ID } from '../../lib/roiRules.ts'
import type { Roi, RoiConfig, RoiRule, RoiSaveRequest, RoiSchedule } from '../../types/roi.ts'
import { mockRoiConfigs, unsavedRoiConfig } from '../fixtures/rois.ts'

const BASE = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

// R-01 GET·R-02 PUT /cameras/{camera_id}/rois (API 설계서 6장)
// 저장한 값은 이 탭의 메모리에만 남는다. 새로고침하면 fixtures/rois.ts 초기값으로 돌아간다
// applied(엔진 적용 상태)는 W-04 화면에서 쓰지 않아 fixture 값을 그대로 둔다(2026-12-17 팀 결정)

/** 탭 안 저장소. fixture를 깊은 복사해 쓴다 */
const store: Record<string, RoiConfig> = structuredClone(mockRoiConfigs)

/** 저장 중 상태를 화면에서 볼 수 있게 늦춘다 */
const SAVE_DELAY_MS = 300

const ROI_ID_PATTERN = /^[a-z0-9-]+$/
const TIME_PATTERN = /^([01]\d|2[0-3]):[0-5]\d$/
const DWELL_MIN_MS = 10_000
const DWELL_MAX_MS = 600_000

function errorBody(code: string, message: string, status: number) {
  return HttpResponse.json<ApiErrorBody>({ error: { code, message } }, { status })
}

function cameraNotFound() {
  return errorBody('CAMERA_NOT_FOUND', '등록되지 않은 카메라입니다.', 404)
}

const isPositiveInt = (v: unknown) => typeof v === 'number' && Number.isInteger(v) && v > 0

/** 유형별 필수 밀리초 키 */
const REQUIRED_MS_KEYS: Record<string, readonly string[]> = {
  intrusion: ['min_ms', 'clear_ms'],
  loitering: ['dwell_ms', 'clear_ms'],
  leaving: ['lookback_ms'],
  fall: ['hold_ms', 'clear_ms'],
}

function invalidSchedule(schedule: RoiSchedule | null | undefined): string | null {
  if (schedule == null) return null
  if (schedule.tz !== 'Asia/Seoul') return '시간대는 Asia/Seoul이어야 합니다.'
  if (!Array.isArray(schedule.windows) || schedule.windows.length === 0) return '시간대 창이 필요합니다.'
  for (const { days, start, end } of schedule.windows) {
    if (!Array.isArray(days) || days.length === 0 || days.some((d) => !Number.isInteger(d) || d < 1 || d > 7)) {
      return '요일은 1~7 가운데 하나 이상이어야 합니다.'
    }
    if (!TIME_PATTERN.test(start) || !TIME_PATTERN.test(end)) return '시각은 HH:MM 형식이어야 합니다.'
    if (start === end) return '시작과 종료 시각이 같을 수 없습니다.'
  }
  return null
}

function invalidRule(rule: RoiRule): string | null {
  const keys = REQUIRED_MS_KEYS[rule.type]
  if (keys == null) return `지원하지 않는 규칙 유형입니다: ${rule.type}`
  for (const key of keys) {
    if (!isPositiveInt(rule[key])) return `${key}는 1 이상의 정수여야 합니다.`
  }
  if (rule.type === 'loitering' && (rule.dwell_ms! < DWELL_MIN_MS || rule.dwell_ms! > DWELL_MAX_MS)) {
    return '배회 체류 시간은 10초~10분이어야 합니다.'
  }
  if (rule.type === 'leaving' && rule.requires !== 'intrusion') return 'requires는 intrusion이어야 합니다.'
  if (rule.type === 'fall' && !(typeof rule.aspect_ratio_min === 'number' && rule.aspect_ratio_min > 0)) {
    return 'aspect_ratio_min은 0보다 커야 합니다.'
  }
  if ('min_conf' in rule) return 'min_conf는 서버 전용 설정입니다.'
  return invalidSchedule(rule.schedule)
}

/** ROI 안의 규칙 구성: 하나 이상, 유형 중복 없음, 쓰러짐은 roi-full에만(roi-full은 쓰러짐 하나만) */
function invalidRuleTypes(roi: Roi): string | null {
  if (!Array.isArray(roi.rules) || roi.rules.length === 0) return '규칙이 하나 이상 필요합니다.'
  const types = roi.rules.map((rule) => rule.type)
  if (new Set(types).size !== types.length) return '같은 ROI에 동일한 유형의 규칙을 중복 등록할 수 없습니다.'
  if (roi.roi_id === ROI_FULL_ID) {
    return types.length === 1 && types[0] === 'fall' ? null : 'roi-full에는 쓰러짐(fall) 규칙 하나만 설정해야 합니다.'
  }
  return types.includes('fall') ? '쓰러짐(fall) 규칙은 roi-full에만 설정할 수 있습니다.' : null
}

/**
 * R-02 요청 검사. 문제가 없으면 null, 있으면 400 문구
 * 백엔드 R-02 검사(PR #225)와 같은 조건으로 맞춘다. dwell_ms 말고는 API 설계서 6장에 조건이 없다
 */
function invalidReason(body: Partial<RoiSaveRequest>): string | null {
  if (body.common == null || !Array.isArray(body.rois)) return 'common과 rois가 필요합니다.'
  if (!isPositiveInt(body.common.track_lost_ms) || !isPositiveInt(body.common.cooldown_ms)) {
    return 'common 값은 1 이상의 정수여야 합니다.'
  }
  const ids = new Set<string>()
  const names = new Set<string>()
  for (const roi of body.rois) {
    if (typeof roi.roi_id !== 'string' || !ROI_ID_PATTERN.test(roi.roi_id)) return `roi_id 형식이 잘못되었습니다: ${roi.roi_id}`
    if (ids.has(roi.roi_id)) return `roi_id가 중복되었습니다: ${roi.roi_id}`
    ids.add(roi.roi_id)
    const name = typeof roi.name === 'string' ? roi.name.trim() : ''
    if (name === '') return `${roi.roi_id}: 이름이 필요합니다.`
    if (names.has(name)) return `ROI 이름이 중복되었습니다: ${name}`
    names.add(name)
    if (!Array.isArray(roi.polygon) || roi.polygon.length < 3) return `${roi.roi_id}: 꼭짓점이 3개보다 적습니다.`
    if (roi.polygon.some((p) => p.some((v) => typeof v !== 'number' || v < 0 || v > 1))) {
      return `${roi.roi_id}: 좌표는 0~1이어야 합니다.`
    }
    if (hasZeroArea(roi.polygon)) return `${roi.roi_id}: 넓이는 0보다 커야 합니다.`
    const reason = invalidRuleTypes(roi) ?? roi.rules.map(invalidRule).find((r) => r != null)
    if (reason != null) return `${roi.roi_id}: ${reason}`
  }
  if (!ids.has(ROI_FULL_ID)) return 'roi-full 영역이 필요합니다.'
  return null
}

export const roiHandlers = [
  http.get<{ cameraId: string }, never, RoiConfig | ApiErrorBody>(
    `${BASE}/cameras/:cameraId/rois`,
    ({ params }) => {
      const config = store[params.cameraId]
      return config == null ? cameraNotFound() : HttpResponse.json<RoiConfig>(config)
    },
  ),

  http.put<{ cameraId: string }, Partial<RoiSaveRequest>, RoiConfig | ApiErrorBody>(
    `${BASE}/cameras/:cameraId/rois`,
    async ({ params, request }) => {
      await delay(SAVE_DELAY_MS)
      const current = store[params.cameraId]
      if (current == null) return cameraNotFound()

      const body = await request.json()
      // 편집 기준 버전이 다르면 409 (처음 저장할 때 편집 기준은 null)
      if ((body.config_version ?? null) !== current.config_version) {
        return errorBody('CONFIG_CONFLICT', '다른 사용자가 먼저 저장했습니다.', 409)
      }
      const reason = invalidReason(body)
      if (reason != null) return errorBody('INVALID_PARAMETER', reason, 400)

      const saved: RoiConfig = {
        ...current,
        config_version: (current.config_version ?? 0) + 1,
        updated_at: Date.now(),
        common: structuredClone(body.common!),
        rois: structuredClone(body.rois!),
      }
      store[params.cameraId] = saved
      return HttpResponse.json<RoiConfig>(saved)
    },
  ),
]

/**
 * 화면 확인용 콘솔 함수 (mock 모드에서만 window.__mockRoi). 바꾼 뒤에는 화면을 다시 불러오거나 카메라를 다시 고른다
 * - reset(cameraId): 저장 전 상태(config_version·common null, roi-full만)
 * - restore(cameraId): fixture 초기값(cam2의 "진열대 앞" ROI 포함)
 * - bump(cameraId): 다른 사용자가 먼저 저장한 것처럼 버전만 올린다. 이 상태에서 [저장]하면 409
 * - get(cameraId): 지금 저장된 값
 */
export const mockRoiControls = {
  reset(cameraId: string) {
    if (store[cameraId] == null) return console.warn(`[mockRoi] 없는 카메라: ${cameraId}`)
    store[cameraId] = unsavedRoiConfig(cameraId)
    console.info(`[mockRoi] ${cameraId}: 저장 전 상태로 바꿨습니다. 화면을 다시 불러오십시오.`)
  },
  restore(cameraId: string) {
    const original = mockRoiConfigs[cameraId]
    if (original == null) return console.warn(`[mockRoi] 없는 카메라: ${cameraId}`)
    store[cameraId] = structuredClone(original)
    console.info(`[mockRoi] ${cameraId}: 처음 값으로 되돌렸습니다. 화면을 다시 불러오십시오.`)
  },
  bump(cameraId: string) {
    const current = store[cameraId]
    if (current == null) return console.warn(`[mockRoi] 없는 카메라: ${cameraId}`)
    store[cameraId] = { ...current, config_version: (current.config_version ?? 0) + 1, updated_at: Date.now() }
    console.info(`[mockRoi] ${cameraId}: 버전을 ${store[cameraId].config_version}(으)로 올렸습니다. 지금 화면에서 저장하면 409입니다.`)
  },
  get(cameraId: string) {
    return structuredClone(store[cameraId])
  },
}
