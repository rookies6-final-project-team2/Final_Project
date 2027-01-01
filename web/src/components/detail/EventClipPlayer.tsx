import { useEffect, useRef, useState, type CSSProperties } from 'react'
import { probeError } from '../../api/client.ts'
import { useEventDetections } from '../../hooks/useEventDetections.ts'
import {
  CLIP_MESSAGES,
  clipFailure,
  clipPlayback,
  isSameOrigin,
  RECORDING_POLL_MS,
  type ClipFailure,
} from '../../lib/clipSource.ts'
import { absoluteTime, formatClock, seekTarget, timelineMarkers } from '../../lib/clipTimeline.ts'
import { detectionAt } from '../../lib/detectionAt.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import type { Roi } from '../../types/roi.ts'
import VideoFrame from '../dashboard/VideoFrame.tsx'
import ClipOverlay from './ClipOverlay.tsx'
import ClipTimeline from './ClipTimeline.tsx'

interface EventClipPlayerProps {
  detail: EventDetail
  /** E-02 다시 불러오기 (녹화 반영 대기, 구간 변경) */
  refetch: () => Promise<unknown>
  /** 이 이벤트의 ROI (R-01). 찾지 못했거나 감시 구역을 그리지 않는 화면이면 null */
  roi: Roi | null
  /** 영상 위아래에 놓이는 다른 요소의 높이 합(px). 화면마다 달라 감싼 쪽이 준다. 기본은 W-03 배치 */
  reservedHeight?: number
  /**
   * "탐지 박스"·"ROI 표시" 켜고 끄기를 보일지. 기본 true(W-03)
   * false면 토글 없이 탐지 박스를 항상 그린다(W-05 라벨 검토, 12/17 팀 결정). 감시 구역은 roi를 넘긴 경우에만 그린다
   */
  showOverlayToggles?: boolean
}

/**
 * 영상·시간축·컨트롤 묶음의 폭. 넓은 화면에서도 첫 화면에 다 보이도록 영상 높이를 화면 높이 기준으로 줄이고 가운데에 둔다
 * 300px = 영상 위(헤더 60 + 본문 여백 24 + 제목 약 28 + 간격 20 + 패널 안쪽 15 ≈ 147)
 *       + 영상 아래(간격 · 두 줄 시간축 · 재생 컨트롤 36 · 패널 안쪽 15 ≈ 129) + 아래 여백 24
 * 1440×900에서는 상한(1024px)이 왼쪽 열(약 926px)보다 넓어 Figma 배치 그대로다. 아주 낮은 창에서도 560px보다 작아지지 않는다
 */
const W03_RESERVED_HEIGHT = 300

function columnStyle(reservedHeight: number): CSSProperties {
  return { width: `min(100%, max(560px, calc((100dvh - ${reservedHeight}px) * 16 / 9)))` }
}

/** 영상 크기를 알기 전 (E-03 width·height도 없을 때) */
const DEFAULT_VIDEO_SIZE = { width: 16, height: 9 }

/**
 * 재생 실패 이유별 안내 (화면설계서 6장·8장 #3)
 * TODO(임시 문구, #164): 구간 변경 재조회 중 문구는 문서에 없다
 */
const FAILURE_MESSAGES: Record<ClipFailure, string> = {
  recording: CLIP_MESSAGES.recording,
  expired: CLIP_MESSAGES.expired,
  unavailable: CLIP_MESSAGES.unavailable,
  segment_changed: '구간 목록을 다시 불러오는 중입니다.',
  server_off: CLIP_MESSAGES.serverOff,
  failed: CLIP_MESSAGES.failed,
}

const toggleClass = 'flex cursor-pointer items-center gap-1.5 text-[13px] text-mute select-none hover:text-ivory'

// 녹화 영상·시간축·재생 컨트롤 (화면설계서 W-03 #3~#5, API 설계서 7.2~7.4, Figma 디자인 v0.3 "W-03_이벤트상세")
// - 재생 경로는 lib/clipSource.ts: E-02 clip.url이 있으면 그것, 없으면 E-04를 연속 구간(segments)마다 요청
// - 구간이 여러 개면 한 구간이 끝날 때 다음 구간으로 이어 재생한다. 시간축은 재생 범위 전체 하나
// - bbox: 재생 중인 구간 시작 시각 + video.currentTime × 1000으로 E-03 프레임을 찾는다 (lib/detectionAt.ts)
// - 재생이 실패하면 같은 주소의 오류 코드를 한 번 확인해 6장 문구로 나눈다(<video>는 응답 코드를 알려 주지 않음)
//   같은 출처 주소일 때만 확인한다. TODO(팀 확인, #164): S3 presigned URL(clip.url)은 다른 출처라 CORS로 확인할 수 없어 일반 오류 문구
function EventClipPlayer({
  detail,
  refetch,
  roi,
  reservedHeight = W03_RESERVED_HEIGHT,
  showOverlayToggles = true,
}: EventClipPlayerProps) {
  const playback = clipPlayback(detail)
  const segments = playback.kind === 'play' ? playback.segments : []
  const segmentsKey = segments.map((s) => s.src).join('|')
  const clip = detail.clip
  const range = clip != null ? { start_at: clip.start_at, end_at: clip.end_at } : null
  // 시간축 빨간 구간(이벤트 구간): 진입 ~ 종료. 진행 중(ended_at=null)이면 재생 범위 끝까지 칠한다
  // TODO(임시 규칙, #164): 화면설계서 W-03 #4에 진행 중 이벤트 구간 규칙이 없다
  const eventRange = range != null ? { start_at: detail.entered_at, end_at: detail.ended_at ?? range.end_at } : null
  const detections = useEventDetections(detail.event_id, playback.kind === 'play')

  const videoRef = useRef<HTMLVideoElement>(null)
  /** 구간을 바꾼 뒤 새 video가 준비되면 옮길 위치(초)와 이어서 재생할지 */
  const pendingRef = useRef<{ time: number; play: boolean } | null>(null)
  /** 구간 변경(CLIP_SEGMENT_NOT_FOUND)으로 E-02를 이미 다시 불러온 주소. 같은 주소로 또 실패하면 일반 오류로 둔다 */
  const resyncedRef = useRef(new Set<string>())

  const [segmentIndex, setSegmentIndex] = useState(0)
  const [currentTs, setCurrentTs] = useState<number | null>(null)
  const [playing, setPlaying] = useState(false)
  const [videoSize, setVideoSize] = useState<{ width: number; height: number } | null>(null)
  const [failure, setFailure] = useState<{ src: string; kind: ClipFailure } | null>(null)
  /** [다시 시도]·녹화 반영 대기 재시도마다 video를 새로 만든다 */
  const [attempt, setAttempt] = useState(0)
  const [showBoxes, setShowBoxes] = useState(true)
  const [showRoi, setShowRoi] = useState(true)

  // 재생할 구간 목록이 바뀌면(E-02 재조회로 구간 변경, clip.url 업로드 등) 처음부터. 렌더 중에 이전 값과 비교해 맞춘다
  const [prevKey, setPrevKey] = useState(segmentsKey)
  if (prevKey !== segmentsKey) {
    setPrevKey(segmentsKey)
    setSegmentIndex(0)
    setCurrentTs(null)
    setPlaying(false)
    setFailure(null)
  }

  const index = Math.min(segmentIndex, Math.max(0, segments.length - 1))
  const segment = segments[index] ?? null
  const segmentStart = segment?.start_at ?? 0
  const segmentSrc = segment?.src ?? null
  const activeFailure = failure != null && failure.src === segmentSrc ? failure.kind : null

  // 재생 중 시각 갱신: 영상 프레임마다(requestVideoFrameCallback, 없으면 requestAnimationFrame)
  useEffect(() => {
    const video = videoRef.current
    if (video == null || !playing) return
    let cancelled = false
    let handle = 0
    const useFrameCallback = 'requestVideoFrameCallback' in video
    const tick = () => {
      if (cancelled) return
      setCurrentTs(segmentStart + video.currentTime * 1000)
      schedule()
    }
    const schedule = () => {
      handle = useFrameCallback ? video.requestVideoFrameCallback(tick) : requestAnimationFrame(tick)
    }
    schedule()
    return () => {
      cancelled = true
      if (useFrameCallback) video.cancelVideoFrameCallback(handle)
      else cancelAnimationFrame(handle)
    }
  }, [playing, segmentStart, segmentSrc, attempt])

  // 녹화 반영 대기: E-02 clip.status=recording이거나 E-04가 409 CLIP_RECORDING이면 주기적으로 다시 불러온다
  // TODO(임시 규칙, #85): 간격은 W-01 구간 재생과 같은 5초
  const recording = (playback.kind === 'message' && playback.recording) || activeFailure === 'recording'
  useEffect(() => {
    if (!recording) return
    const id = window.setInterval(() => {
      void refetch()
      if (activeFailure === 'recording') {
        setFailure(null)
        setAttempt((n) => n + 1)
      }
    }, RECORDING_POLL_MS)
    return () => window.clearInterval(id)
  }, [recording, activeFailure, refetch])

  // 구간 변경(404 CLIP_SEGMENT_NOT_FOUND): E-02를 다시 불러온다 (화면설계서 6장 "구간 변경")
  useEffect(() => {
    if (activeFailure !== 'segment_changed' || segmentSrc == null) return
    const src = segmentSrc
    let cancelled = false
    void refetch().then(() => {
      if (cancelled) return
      resyncedRef.current.add(src)
      // 구간 목록이 바뀌었으면 위의 비교가 처음부터 다시 시작한다. 같으면 한 번 더 시도
      setFailure(null)
      setAttempt((n) => n + 1)
    })
    return () => {
      cancelled = true
    }
  }, [activeFailure, segmentSrc, refetch])

  if (playback.kind === 'message' || range == null || eventRange == null || segment == null) {
    return (
      <div style={columnStyle(reservedHeight)} className="mx-auto flex flex-col gap-3">
        <VideoFrame message={playback.kind === 'message' ? playback.text : CLIP_MESSAGES.none} />
        {range != null && eventRange != null && (
          <ClipTimeline
            range={range}
            markers={timelineMarkers(detail, range)}
            gaps={clip?.gaps ?? []}
            eventRange={eventRange}
            currentTs={null}
          />
        )}
      </div>
    )
  }

  const video = () => videoRef.current
  const updateTime = () => {
    const v = video()
    if (v != null) setCurrentTs(absoluteTime(segment, v.currentTime))
  }

  const seek = (ts: number) => {
    const last = segments.length - 1
    const target = seekTarget(segments, ts) ?? {
      index: last,
      time: (segments[last].end_at - segments[last].start_at) / 1000,
    }
    setCurrentTs(Math.max(ts, segments[target.index].start_at))
    const v = video()
    if (target.index === index && v != null) {
      v.currentTime = target.time
    } else {
      pendingRef.current = { time: target.time, play: playing }
      setSegmentIndex(target.index)
    }
  }

  const togglePlay = () => {
    const v = video()
    if (v == null || activeFailure != null) return
    if (!v.paused) {
      v.pause()
      return
    }
    // 마지막 구간 끝에서 다시 누르면 처음부터
    if (v.ended && index === segments.length - 1 && index > 0) {
      pendingRef.current = { time: 0, play: true }
      setSegmentIndex(0)
      return
    }
    void v.play().catch(() => {})
  }

  const onLoadedMetadata = () => {
    const v = video()
    if (v == null) return
    if (v.videoWidth > 0 && v.videoHeight > 0) setVideoSize({ width: v.videoWidth, height: v.videoHeight })
    const pending = pendingRef.current
    pendingRef.current = null
    if (pending != null) {
      v.currentTime = pending.time
      if (pending.play) void v.play().catch(() => {})
    }
    updateTime()
  }

  // 한 구간이 끝나면 다음 구간으로 이어 재생한다 (녹화 공백은 건너뜀)
  const onEnded = () => {
    if (index < segments.length - 1) {
      pendingRef.current = { time: 0, play: true }
      setSegmentIndex(index + 1)
      setCurrentTs(segments[index + 1].start_at)
    } else {
      setPlaying(false)
      setCurrentTs(segment.end_at)
    }
  }

  const onError = () => {
    const src = segment.src
    const fromPlayback = segment.playback
    setPlaying(false)
    const resolve = async (): Promise<ClipFailure> => {
      if (!isSameOrigin(src)) return 'failed'
      try {
        const error = await probeError(src)
        const kind = error == null ? 'failed' : clipFailure(error)
        // 502 "영상 서버가 꺼져 있어…"는 clip.url 없이 E-04를 쓸 때만 (화면설계서 8장 #3)
        if (kind === 'server_off' && !fromPlayback) return 'failed'
        if (kind === 'segment_changed' && resyncedRef.current.has(src)) return 'failed'
        return kind
      } catch {
        // 네트워크·CORS 오류로 확인하지 못함
        return 'failed'
      }
    }
    void resolve().then((kind) => setFailure({ src, kind }))
  }

  const retry = () => {
    setFailure(null)
    setAttempt((n) => n + 1)
  }

  const bbox =
    showBoxes && currentTs != null && detections.data != null
      ? detectionAt(detections.data, currentTs, clip?.gaps ?? [])
      : null
  const overlaySize =
    videoSize ??
    (detections.data?.width != null && detections.data.height != null &&
    detections.data.width > 0 && detections.data.height > 0
      ? { width: detections.data.width, height: detections.data.height }
      : DEFAULT_VIDEO_SIZE)
  const elapsed = (currentTs ?? range.start_at) - range.start_at
  const total = range.end_at - range.start_at

  return (
    <div style={columnStyle(reservedHeight)} className="mx-auto flex flex-col gap-3">
      {activeFailure != null ? (
        <VideoFrame
          message={FAILURE_MESSAGES[activeFailure]}
          action={activeFailure === 'failed' ? { label: '다시 시도', onClick: retry } : undefined}
        />
      ) : (
        <VideoFrame>
          <video
            key={`${segment.src}#${attempt}`}
            ref={videoRef}
            src={segment.src}
            muted
            playsInline
            preload="metadata"
            onClick={togglePlay}
            onLoadedMetadata={onLoadedMetadata}
            onTimeUpdate={updateTime}
            onSeeked={updateTime}
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            onEnded={onEnded}
            onError={onError}
            className="size-full cursor-pointer object-contain"
          />
          <ClipOverlay videoSize={overlaySize} roi={showRoi ? roi : null} bbox={bbox} />
          <span className="pointer-events-none absolute top-3 left-3 rounded-full border border-line2 bg-night/70 px-2.5 py-0.5 text-[11px] text-ivory">
            녹화 영상
          </span>
        </VideoFrame>
      )}

      <ClipTimeline
        range={range}
        markers={timelineMarkers(detail, range)}
        gaps={clip?.gaps ?? []}
        eventRange={eventRange}
        currentTs={currentTs ?? range.start_at}
        onSeek={activeFailure == null ? seek : undefined}
      />

      {/* 재생 컨트롤 (화면설계서 W-03 #5) */}
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={togglePlay}
          disabled={activeFailure != null}
          className="h-9 w-[72px] rounded-full bg-ivory text-sm font-bold text-night hover:bg-ivory/85 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {playing ? '일시정지' : '재생'}
        </button>
        <p className="text-[13px] text-mute tabular-nums">
          {formatClock(elapsed)} / {formatClock(total)}
        </p>
        {showOverlayToggles && (
          <div className="ml-auto flex items-center gap-4">
            <label className={toggleClass}>
              <input
                type="checkbox"
                checked={showBoxes}
                onChange={(e) => setShowBoxes(e.target.checked)}
                className="size-3.5 accent-ivory"
              />
              탐지 박스
            </label>
            <label className={toggleClass}>
              <input
                type="checkbox"
                checked={showRoi}
                onChange={(e) => setShowRoi(e.target.checked)}
                className="size-3.5 accent-ivory"
              />
              ROI 표시
            </label>
          </div>
        )}
      </div>
    </div>
  )
}

export default EventClipPlayer
