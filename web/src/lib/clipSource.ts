// 구간 영상 재생 경로와 상태 문구 (화면설계서 4.3·6장·8장 #3, API 설계서 7.2 clip · 7.4 E-04)
// W-01 구간 재생 탭(ClipView)과 W-03·W-05 녹화 영상(EventClipPlayer)이 함께 쓴다
import { eventClipUrl } from '../api/events.ts'
import { ApiError } from '../api/client.ts'
import type { EventDetail } from '../types/eventDetail.ts'

/** 녹화 반영 대기(clip.status=recording, E-04 409 CLIP_RECORDING) 중 E-02 재조회 간격. TODO(임시 규칙, #85) */
export const RECORDING_POLL_MS = 5000

/** 재생할 연속 구간 하나. 영상 0초의 절대 시각이 start_at */
export interface PlayableSegment {
  start_at: number
  end_at: number
  src: string
  /** E-04(Playback)면 true, E-02 clip.url(S3 이벤트 클립)이면 false */
  playback: boolean
}

export type ClipPlayback =
  | { kind: 'play'; segments: PlayableSegment[] }
  | { kind: 'message'; text: string; recording: boolean }

/** 화면설계서 6장 */
export const CLIP_MESSAGES = {
  recording: '녹화를 반영하는 중입니다.',
  expired: '보관 기간이 지나 영상이 없습니다.',
  unavailable: '이 구간의 녹화가 없습니다.',
  /** 화면설계서 8장 #3: clip.url이 없고 E-04가 502 */
  serverOff: '영상 서버가 꺼져 있어 지금은 재생할 수 없습니다.',
  /** TODO(임시 문구, #85): 그 밖의 재생 실패는 문서에 없다 */
  failed: '영상을 불러오지 못했습니다.',
  /** TODO(임시 문구, #85): clip이 없을 때는 문서에 없다 */
  none: '재생할 구간이 없습니다.',
} as const

const message = (text: string, recording = false): ClipPlayback => ({ kind: 'message', text, recording })

/**
 * 재생 경로 (화면설계서 8장 #3, 12/10 결정): E-02 clip.url(S3 이벤트 클립)이 있으면 그것, 없을 때만 E-04(Playback)
 * - clip.url: 구간 하나로 본다. 0초 = clip.start_at으로 가정
 *   TODO(팀 확인, #164): S3 클립의 시간 기준과 녹화 공백이 있을 때 공백을 빼고 이어 붙이는지 문서에 없다
 * - E-04: clip.status=ready면 segments[]마다 segment_start_at으로 요청. segments가 비어 있으면 생략(첫 구간)
 */
export function clipPlayback(detail: EventDetail): ClipPlayback {
  const clip = detail.clip
  if (clip == null) return message(CLIP_MESSAGES.none)
  if (clip.url) {
    return {
      kind: 'play',
      segments: [{ start_at: clip.start_at, end_at: clip.end_at, src: clip.url, playback: false }],
    }
  }
  switch (clip.status) {
    case 'ready': {
      const segments: PlayableSegment[] =
        clip.segments.length > 0
          ? clip.segments.map((s) => ({
              start_at: s.start_at,
              end_at: s.end_at,
              src: eventClipUrl(detail.event_id, s.start_at),
              playback: true,
            }))
          : [{ start_at: clip.start_at, end_at: clip.end_at, src: eventClipUrl(detail.event_id), playback: true }]
      return { kind: 'play', segments }
    }
    case 'expired':
      return message(CLIP_MESSAGES.expired)
    case 'unavailable':
      return message(CLIP_MESSAGES.unavailable)
    case 'recording':
      return message(CLIP_MESSAGES.recording, true)
    default:
      return message(CLIP_MESSAGES.none)
  }
}

export type ClipSource = { kind: 'play'; src: string } | { kind: 'message'; text: string }

/** W-01 구간 재생 탭: 첫 구간만 재생한다 */
export function clipSource(detail: EventDetail): ClipSource {
  const playback = clipPlayback(detail)
  if (playback.kind === 'message') return { kind: 'message', text: playback.text }
  return { kind: 'play', src: playback.segments[0].src }
}

/**
 * 재생 실패 이유 (E-04 오류 코드, API 설계서 2.3·7.4)
 * - recording: 409 CLIP_RECORDING → 문구 후 E-02 재조회
 * - segment_changed: 404 CLIP_SEGMENT_NOT_FOUND → E-02 재조회 (화면설계서 6장 "구간 변경")
 * - server_off: 502 (E-04만. clip.url 재생에는 쓰지 않는다)
 * - failed: 그 밖의 오류, 또는 오류 코드를 확인할 수 없음
 */
export type ClipFailure = 'recording' | 'expired' | 'unavailable' | 'segment_changed' | 'server_off' | 'failed'

export function clipFailure(error: unknown): ClipFailure {
  if (!(error instanceof ApiError)) return 'failed'
  if (error.status === 409 && error.code === 'CLIP_RECORDING') return 'recording'
  if (error.status === 404) {
    if (error.code === 'CLIP_EXPIRED') return 'expired'
    if (error.code === 'CLIP_UNAVAILABLE') return 'unavailable'
    if (error.code === 'CLIP_SEGMENT_NOT_FOUND') return 'segment_changed'
  }
  if (error.status === 502) return 'server_off'
  return 'failed'
}

/** 같은 출처 주소인지. 다른 출처(S3 presigned URL 등)는 오류 코드 확인 요청을 보내지 않는다 (CORS) */
export function isSameOrigin(url: string): boolean {
  try {
    return new URL(url, window.location.href).origin === window.location.origin
  } catch {
    return false
  }
}
