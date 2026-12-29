import type { UseQueryResult } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { notFoundMessage } from '../../lib/apiErrorMessage.ts'
import { clipSource, RECORDING_POLL_MS } from '../../lib/clipSource.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import VideoFrame from './VideoFrame.tsx'

interface ClipViewProps {
  /** E-02 조회 결과 (useEventDetail) */
  query: UseQueryResult<EventDetail>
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
    // <video>만으로는 E-04의 409·404·502를 구분할 수 없어 지금은 임시 문구 하나로 묶는다
    // TODO(E-04 오류 구분, #85): 502 "영상 서버가 꺼져 있어 지금은 재생할 수 없습니다"(화면설계서 8장 #3), 409 CLIP_RECORDING, 404 CLIP_SEGMENT_NOT_FOUND(E-02 재조회)는 이벤트 상세(EventClipPlayer)처럼 probeError로 오류 코드를 확인해 나눈다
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
