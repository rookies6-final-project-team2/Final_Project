import type { UseQueryResult } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { eventClipUrl } from '../../api/events.ts'
import { notFoundMessage } from '../../lib/apiErrorMessage.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import VideoFrame from './VideoFrame.tsx'

/** 녹화 반영 대기(clip.status=recording) 중 E-02 재조회 간격. TODO(임시 규칙, #85) */
const RECORDING_POLL_MS = 5000

interface ClipViewProps {
  /** E-02 조회 결과 (useEventDetail) */
  query: UseQueryResult<EventDetail>
}

type ClipSource = { kind: 'play'; src: string } | { kind: 'message'; text: string }

/**
 * 재생 경로 (화면설계서 8장 #3, 12/10 결정): E-02 clip.url(S3 이벤트 클립)이 있으면 그것, 없을 때만 E-04(Playback)
 * 상태 문구는 화면설계서 6장. 문서에 없는 문구는 TODO(임시 문구)
 */
function clipSource(detail: EventDetail): ClipSource {
  const clip = detail.clip
  // TODO(임시 문구, #85)
  if (clip == null) return { kind: 'message', text: '재생할 구간이 없습니다.' }
  if (clip.url) return { kind: 'play', src: clip.url }
  switch (clip.status) {
    case 'ready':
      // TODO(#85): 여러 연속 구간 선택과 공백 시간축은 W-03 범위. 지금은 첫 구간
      return { kind: 'play', src: eventClipUrl(detail.event_id, clip.segments[0]?.start_at) }
    case 'expired':
      return { kind: 'message', text: '보관 기간이 지나 영상이 없습니다' }
    case 'unavailable':
      return { kind: 'message', text: '이 구간의 녹화가 없습니다' }
    case 'recording':
      return { kind: 'message', text: '녹화를 반영하는 중입니다' }
    default:
      return { kind: 'message', text: '재생할 구간이 없습니다.' }
  }
}

// 구간 재생 탭 (화면설계서 W-01 #13, API 설계서 7.2 clip · 7.4 E-04)
function ClipView({ query }: ClipViewProps) {
  const detail = query.data
  const { refetch } = query
  // 재생에 실패한 주소. 같은 주소를 보여 주는 동안 실패 문구를 띄운다
  const [failedSrc, setFailedSrc] = useState<string | null>(null)
  // [다시 시도]마다 video를 새로 만들어 다시 요청한다
  const [attempt, setAttempt] = useState(0)

  const recording = detail?.clip?.url == null && detail?.clip?.status === 'recording'
  useEffect(() => {
    if (!recording) return
    const id = window.setInterval(() => void refetch(), RECORDING_POLL_MS)
    return () => window.clearInterval(id)
  }, [recording, refetch])

  if (detail == null) {
    if (query.isPending) return <VideoFrame message="불러오는 중입니다." />
    // 404는 다시 시도해도 같으므로 문구만 보인다 (이벤트 없음 / 백엔드 미구현)
    const notFound = notFoundMessage(query.error)
    if (notFound != null) return <VideoFrame message={notFound} />
    // TODO(임시 문구, #85)
    return (
      <VideoFrame message="영상을 불러오지 못했습니다." action={{ label: '다시 시도', onClick: () => void refetch() }} />
    )
  }

  const source = clipSource(detail)
  if (source.kind === 'message') return <VideoFrame message={source.text} />

  if (failedSrc === source.src) {
    // <video>로는 E-04의 409·404·502를 구분할 수 없어 문구 하나로 묶는다
    // TODO(E 단계, #85): 502 "영상 서버가 꺼져 있어 지금은 재생할 수 없습니다"(화면설계서 8장 #3),
    //   409 CLIP_RECORDING, 404 CLIP_SEGMENT_NOT_FOUND(E-02 재조회)는 오류 코드를 확인하는 요청을 따로 둬서 처리
    // TODO(임시 문구, #85)
    return (
      <VideoFrame
        message="영상을 불러오지 못했습니다."
        action={{
          label: '다시 시도',
          onClick: () => {
            setFailedSrc(null)
            setAttempt((n) => n + 1)
          },
        }}
      />
    )
  }

  return (
    <VideoFrame>
      <video
        key={`${source.src}#${attempt}`}
        src={source.src}
        controls
        playsInline
        onError={() => setFailedSrc(source.src)}
        className="size-full object-contain"
      />
    </VideoFrame>
  )
}

export default ClipView
