import { useMemo } from 'react'
import { Link } from 'react-router'
import type { CameraEventCounts } from '../../hooks/useCameraEventCounts.ts'
import { useLiveRoiVisible } from '../../hooks/useLiveRoiVisible.ts'
import { formatKstTime } from '../../lib/time.ts'
import type { Camera } from '../../types/camera.ts'
import StatusChip from '../StatusChip.tsx'
import { cameraOpenButtonId } from './cameraFocus.ts'
import CameraNameChip from './CameraNameChip.tsx'
import LiveStreamVideo from './LiveStreamVideo.tsx'
import { tileBadge } from './tileBadge.ts'

interface CameraTileProps {
  camera: Camera
  counts: CameraEventCounts
  /** 빨강 박스로 보일 track_id (이 카메라의 진행 중 이벤트 대상, useHighlightTracks) */
  highlightTracks: ReadonlySet<number>
  /** 영상 자리를 누르면 이 카메라를 크게 보기 */
  onOpen: (cameraId: string) => void
}

/** 영상 위 오버레이 바탕: 반투명 night (기존 토큰에 투명도만 준다) */
const overlayClass = 'rounded-full border border-line2 bg-night/75 backdrop-blur-sm'

// 카메라 타일 (화면설계서 W-01 #2·#3). 타일 전체가 16:9 영상 자리이고,
// 이름 칩·상태 배지(위)와 마지막 프레임·[ROI 설정](아래)을 영상 네 모서리에 겹쳐 올린다
// TODO(팀 확인, #85): Figma는 타일 머리줄·아랫줄에 두지만, 영상을 크게 보이려고 영상 위 오버레이로 바꿈
// 영상 자리 전체가 "크게 보기" 버튼이다(맨 아래 층). 영상·칩·배지는 누름을 통과시키고,
// [ROI 설정]·[다시 연결]만 위에서 따로 받아 누르면 그 동작만 하고 크게 보지 않는다
// TODO(임시 규칙, #185): 타일을 눌러 크게 보기는 화면설계서 W-01 #2에 없다
function CameraTile({ camera, counts, highlightTracks, onOpen }: CameraTileProps) {
  const badge = tileBadge(camera, counts)
  // 진행 중이면서 판단 대기인 이벤트가 있을 때만 타일 빨간 테두리 (연결 끊김의 빨간 배지와 구분)
  const hasOpenEvent = (counts.openWaiting ?? 0) > 0
  const liveBoxes = useMemo(() => ({ highlight: highlightTracks }), [highlightTracks])
  const [showRois] = useLiveRoiVisible()

  return (
    <article
      aria-label={`${camera.name} (${camera.camera_id})`}
      className={`relative aspect-video overflow-hidden rounded-lg border bg-night has-[>button:hover]:border-mute has-[>button:focus-visible]:outline-2 has-[>button:focus-visible]:outline-ivory ${
        hasOpenEvent ? 'border-red' : 'border-line2'
      }`}
    >
      <button
        type="button"
        id={cameraOpenButtonId(camera.camera_id)}
        aria-label={`${camera.name} (${camera.camera_id}) 크게 보기`}
        onClick={() => onOpen(camera.camera_id)}
        className="absolute inset-0 size-full cursor-pointer focus-visible:outline-none"
      />
      {/* 영상 자리. WHEP 실시간 영상(webrtc_url), 연결 끊김이면 가운데에 알린다
          ROI 구역(R-01, ROI 표시 토글)·실시간 검출 박스(S-02)는 영상 위, 아래 칩·배지보다 먼저 그려 아래 층에 둔다
          누름은 아래 크게 보기 버튼으로 통과시키고 [다시 연결] 버튼만 받는다 */}
      <div className="pointer-events-none absolute inset-0 [&_button]:pointer-events-auto">
        <LiveStreamVideo
          camera={camera}
          idleText="영상 연결 전입니다."
          showRetry
          liveBoxes={liveBoxes}
          showRois={showRois}
        />
      </div>

      <div className="pointer-events-none absolute inset-x-2 top-2 flex items-center gap-2">
        <CameraNameChip camera={camera} />
        {/* 상태 칩은 자체 테두리가 있어 바탕만 깐다. flex로 칩 높이(22)에 딱 맞춘다 (줄 높이만큼 위로 튀어나오지 않게) */}
        <span className="ml-auto flex shrink-0 rounded-full bg-night/75 backdrop-blur-sm">
          <StatusChip label={badge.label} tone={badge.tone} />
        </span>
      </div>

      <div className="pointer-events-none absolute inset-x-2 bottom-2 flex items-center gap-2">
        <span className={`flex h-[26px] items-center px-2.5 text-xs text-mute ${overlayClass}`}>
          마지막 프레임&nbsp;<span className="text-ivory">{formatKstTime(camera.last_frame_ts)}</span>
        </span>
        <Link
          to={`/roi/${camera.camera_id}`}
          className={`pointer-events-auto ml-auto flex h-[26px] items-center px-2.5 text-xs text-ivory hover:bg-line ${overlayClass}`}
        >
          ROI 설정
        </Link>
      </div>
    </article>
  )
}

export default CameraTile
