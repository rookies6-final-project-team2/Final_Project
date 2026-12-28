import type { UseQueryResult } from '@tanstack/react-query'
import { useEffect, useState, type CSSProperties } from 'react'
import { notFoundMessage } from '../../lib/apiErrorMessage.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import VideoFrame from './VideoFrame.tsx'

/**
 * 이미지 불러오기 실패(업로드 전 403·404) 뒤 다시 시도 간격과 횟수
 * TODO(임시 규칙, #85): 화면설계서 6장은 "잠시 뒤 다시 불러옴"만 정함
 */
const RETRY_DELAY_MS = 5000
const MAX_FAILURES = 6

interface LoadState {
  /** 이 상태가 속한 이벤트. 이벤트가 바뀌면 처음부터 */
  eventId: string | null
  failures: number
  /** 마지막 이미지 불러오기가 실패해 다시 시도를 기다리는 중 */
  failed: boolean
  /** 원본 이미지 비율 (폭 / 높이). 불러오기 전에는 null → 16:9 */
  aspect: number | null
}

const fresh = (eventId: string | null): LoadState => ({ eventId, failures: 0, failed: false, aspect: null })

interface SnapshotViewProps {
  /** E-02 조회 결과 (useEventDetail) */
  query: UseQueryResult<EventDetail>
}

// 근거 스냅샷 탭 (화면설계서 W-01 #13, API 설계서 7.2 snapshot {ts, url, track_id, bbox})
// 시작 프레임 이미지와 그 프레임의 대상 bbox(빨강, "대상 #n")
// <img> 오류로는 HTTP 상태를 알 수 없어 모든 실패를 업로드 전(403·404)으로 보고,
// presigned URL은 쿼리를 붙이면 서명이 깨지므로 E-02를 다시 조회해 새 URL로 다시 그린다
function SnapshotView({ query }: SnapshotViewProps) {
  const detail = query.data
  const eventId = detail?.event_id ?? null
  const [stored, setStored] = useState<LoadState>(() => fresh(eventId))
  const load = stored.eventId === eventId ? stored : fresh(eventId)
  const { refetch } = query

  const waiting = load.failed && load.failures < MAX_FAILURES
  useEffect(() => {
    if (!waiting) return
    const id = window.setTimeout(() => {
      void refetch().then(() => setStored((s) => ({ ...s, failed: false })))
    }, RETRY_DELAY_MS)
    return () => window.clearTimeout(id)
  }, [waiting, load.failures, refetch])

  if (detail == null) {
    if (query.isPending) return <VideoFrame message="불러오는 중입니다." />
    // 404는 다시 시도해도 같으므로 문구만 보인다 (이벤트 없음 / 백엔드 미구현)
    const notFound = notFoundMessage(query.error)
    if (notFound != null) return <VideoFrame message={notFound} />
    // TODO(임시 문구, #85)
    return (
      <VideoFrame
        message="근거 이미지를 불러오지 못했습니다."
        action={{ label: '다시 시도', onClick: () => void refetch() }}
      />
    )
  }

  const snapshot = detail.snapshot
  // TODO(임시 문구, #85): snapshot=null(근거 프레임 없음) 문구는 문서에 없음
  if (snapshot == null) return <VideoFrame message="근거 이미지가 없습니다." />

  if (load.failed) {
    if (waiting) return <VideoFrame message="이미지를 준비하는 중입니다." />
    // TODO(임시 문구, #85)
    return (
      <VideoFrame
        message="근거 이미지를 불러오지 못했습니다."
        action={{
          label: '다시 시도',
          onClick: () => {
            setStored(fresh(eventId))
            void refetch()
          },
        }}
      />
    )
  }

  const [x1, y1, x2, y2] = snapshot.bbox
  // 감싼 칸 안에서 원본 비율을 지키는 가장 큰 상자 (cqw·cqh는 감싼 칸 기준). bbox 비율 위치가 이 상자에 맞는다
  const ratio = load.aspect ?? 16 / 9
  const imageBox = { width: `min(100cqw, calc(100cqh * ${ratio}))`, aspectRatio: ratio } as CSSProperties

  return (
    <VideoFrame>
      <div className="absolute inset-0 flex items-center justify-center [container-type:size]">
        <div style={imageBox} className="relative">
          <img
            key={`${snapshot.url}#${load.failures}`}
            src={snapshot.url}
            alt={`근거 프레임, 대상 #${snapshot.track_id}`}
            onLoad={(e) => {
              const img = e.currentTarget
              const aspect = img.naturalHeight > 0 ? img.naturalWidth / img.naturalHeight : null
              setStored({ ...load, failed: false, aspect })
            }}
            onError={() => setStored({ ...load, failed: true, failures: load.failures + 1 })}
            className="size-full"
          />
          {/* 대상 bbox [x1, y1, x2, y2], 영상 크기 대비 0~1 (API 설계서 2.2) */}
          <div
            aria-hidden
            style={{
              left: `${x1 * 100}%`,
              top: `${y1 * 100}%`,
              width: `${(x2 - x1) * 100}%`,
              height: `${(y2 - y1) * 100}%`,
            }}
            className="absolute rounded-sm border-2 border-red"
          >
            <span className="absolute bottom-full left-[-2px] mb-0.5 rounded-sm bg-red-fill px-1.5 text-[11px] font-bold whitespace-nowrap text-ivory">
              대상 #{snapshot.track_id}
            </span>
          </div>
        </div>
      </div>
    </VideoFrame>
  )
}

export default SnapshotView
