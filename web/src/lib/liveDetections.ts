// S-02 실시간 검출 박스 저장소 (API 설계서 4.1, 화면설계서 W-01 #4·#14, 3.3)
// 대시보드당 S-02 연결 하나(useLiveDetectionsStream)가 받은 값을 카메라별로 모으고,
// 영상 위 오버레이(LiveBoxOverlay)는 자기 카메라 박스만 구독한다 (초당 약 5회 갱신이 그 타일에만 간다)
//
// 깜빡임을 막는 규칙
//  - track_id가 있는 박스: track별 마지막 수신 시각을 둔다. 메시지에서 한두 번 빠져도 HOLD_MS 동안은
//    마지막 위치를 유지하고, 그 사이 다시 오면 이어서 그린다. HOLD_MS가 지나면 그 track만 지운다
//    (문서의 "마지막 수신 1초 뒤 숨김"과 같은 값)
//  - track_id가 null인 박스: 메시지끼리 같은 사람인지 알 수 없어 최신 메시지의 null 박스로 통째로 바꾼다.
//    새 메시지 없이 HOLD_MS가 지나면 숨긴다
//  - objects가 빈 목록이면 그 카메라의 박스를 바로 모두 지운다 (엔진 offline 포함)
//  - S-02가 끊기면 모든 카메라 박스를 바로 지운다. 다시 연결되면 백엔드가 보내는 최신 값부터 그린다
// objects 순서는 메시지마다 달라 track_id로 관리하고, 그리는 순서는 track_id 순으로 고정한다
import type { LiveDetectionsEventData } from '../types/stream.ts'

/** [x1, y1, x2, y2], 0~1 */
export type Bbox = [number, number, number, number]

export interface LiveBox {
  /** React key. track은 `t<track_id>`, 번호 없는 박스는 `n<순번>` */
  key: string
  /** 추적 번호. 없으면 null (라벨 없음, 강조 대상 아님) */
  trackId: number | null
  bbox: Bbox
}

/**
 * 박스를 유지하는 시간. 이 시간 동안 같은 track이 오지 않으면 숨긴다
 * 초기값(화면설계서 3.3 "마지막 수신 1초 뒤 박스 숨김", 실측 후 확정)
 */
const HOLD_MS = 1_000

/**
 * WebRTC 화면 지연 보정. 받은 박스를 이 시간 뒤에 반영한다 (API 설계서 4.1 "WebRTC 화면 지연 보정값", WBS 5.5·5.7에서 실측)
 * 엔진 ts는 브라우저 시계와 어긋날 수 있어 받은 시각 기준으로 늦춘다. 기본 0(바로 반영)
 */
const DELAY_MS = (() => {
  const value = Number(import.meta.env.VITE_LIVE_BBOX_DELAY_MS ?? 0)
  return Number.isFinite(value) && value > 0 ? value : 0
})()

export const EMPTY_BOXES: readonly LiveBox[] = []

interface CameraEntry {
  tracks: Map<number, { bbox: Bbox; lastSeen: number }>
  /** 최신 메시지의 번호 없는 박스 */
  anonymous: { boxes: Bbox[]; at: number } | null
  snapshot: readonly LiveBox[]
  listeners: Set<() => void>
  expireTimer: ReturnType<typeof setTimeout> | null
}

const cameras = new Map<string, CameraEntry>()
/** 끊김으로 모두 지울 때마다 1씩 올린다. 지연 반영을 기다리던 지난 메시지를 버리는 데 쓴다 */
let generation = 0

function entryOf(cameraId: string): CameraEntry {
  let entry = cameras.get(cameraId)
  if (entry == null) {
    entry = { tracks: new Map(), anonymous: null, snapshot: EMPTY_BOXES, listeners: new Set(), expireTimer: null }
    cameras.set(cameraId, entry)
  }
  return entry
}

const clamp01 = (v: number) => Math.min(1, Math.max(0, v))

/** 0~1로 자르고 x1 ≤ x2, y1 ≤ y2로 맞춘다. 숫자 4개가 아니면 null (그 박스만 버림) */
function toBbox(value: unknown): Bbox | null {
  if (!Array.isArray(value) || value.length !== 4 || !value.every((v) => typeof v === 'number' && Number.isFinite(v))) {
    return null
  }
  const [a, b, c, d] = (value as number[]).map(clamp01)
  return [Math.min(a, c), Math.min(b, d), Math.max(a, c), Math.max(b, d)]
}

/** 오래된 박스를 지우고 스냅숏을 다시 만든다. 다음 만료 시각에 다시 확인하도록 예약한다 */
function refresh(cameraId: string, entry: CameraEntry, now: number) {
  let nextExpiry = Infinity
  for (const [trackId, track] of entry.tracks) {
    const expiresAt = track.lastSeen + HOLD_MS
    if (expiresAt <= now) entry.tracks.delete(trackId)
    else nextExpiry = Math.min(nextExpiry, expiresAt)
  }
  if (entry.anonymous != null) {
    const expiresAt = entry.anonymous.at + HOLD_MS
    if (expiresAt <= now) entry.anonymous = null
    else nextExpiry = Math.min(nextExpiry, expiresAt)
  }

  const boxes: LiveBox[] = [
    ...(entry.anonymous?.boxes ?? []).map((bbox, i) => ({ key: `n${i}`, trackId: null, bbox })),
    ...[...entry.tracks.entries()]
      .sort(([a], [b]) => a - b)
      .map(([trackId, track]) => ({ key: `t${trackId}`, trackId, bbox: track.bbox })),
  ]
  entry.snapshot = boxes.length === 0 ? EMPTY_BOXES : boxes
  entry.listeners.forEach((listener) => listener())

  if (entry.expireTimer != null) clearTimeout(entry.expireTimer)
  entry.expireTimer =
    nextExpiry === Infinity
      ? null
      : setTimeout(() => refresh(cameraId, entry, Date.now()), nextExpiry - now)
}

function apply(data: LiveDetectionsEventData) {
  if (typeof data.camera_id !== 'string' || !Array.isArray(data.objects)) return
  const entry = entryOf(data.camera_id)
  const now = Date.now()

  if (data.objects.length === 0) {
    // 빈 목록: 그 카메라 박스를 바로 모두 지운다
    entry.tracks.clear()
    entry.anonymous = null
  } else {
    const anonymous: Bbox[] = []
    for (const obj of data.objects) {
      const bbox = toBbox(obj?.bbox)
      if (bbox == null) continue
      if (typeof obj.track_id === 'number' && Number.isFinite(obj.track_id)) {
        entry.tracks.set(obj.track_id, { bbox, lastSeen: now })
      } else {
        anonymous.push(bbox)
      }
    }
    entry.anonymous = anonymous.length > 0 ? { boxes: anonymous, at: now } : null
  }
  refresh(data.camera_id, entry, now)
}

/** S-02 detections 메시지 하나를 반영한다. 지연 보정값이 있으면 그만큼 늦춘다 */
export function receiveLiveDetections(data: LiveDetectionsEventData): void {
  if (DELAY_MS === 0) {
    apply(data)
    return
  }
  const at = generation
  setTimeout(() => {
    if (at === generation) apply(data)
  }, DELAY_MS)
}

/** S-02가 끊겼거나 닫혔을 때: 모든 카메라 박스를 바로 지운다 (지연 반영을 기다리던 메시지도 버림) */
export function clearAllLiveDetections(): void {
  generation += 1
  cameras.forEach((entry, cameraId) => {
    entry.tracks.clear()
    entry.anonymous = null
    refresh(cameraId, entry, Date.now())
  })
}

export function subscribeCameraBoxes(cameraId: string, listener: () => void): () => void {
  const entry = entryOf(cameraId)
  entry.listeners.add(listener)
  return () => {
    entry.listeners.delete(listener)
  }
}

export function getCameraBoxes(cameraId: string): readonly LiveBox[] {
  return cameras.get(cameraId)?.snapshot ?? EMPTY_BOXES
}
