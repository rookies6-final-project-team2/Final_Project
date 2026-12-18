import { Navigate } from 'react-router'
import { useCameras } from '../hooks/useCameras.ts'

/** 다시 시도 버튼 (ROI 설정 화면과 같은 모양) */
const outlineButton =
  'h-9 rounded-full border border-line2 px-4 text-sm font-bold text-ivory hover:bg-line disabled:cursor-not-allowed disabled:opacity-40'

/**
 * /roi: 헤더 [ROI 설정]이 C-01 목록을 받기 전이면 이 경로로 온다. 목록을 받으면 첫 카메라의 W-04로 바꿔 간다(뒤로 가기 기록 없음)
 * 목록이 비었거나 받지 못하면 대시보드 카메라 영역과 같은 문구를 보인다
 * TODO(임시 규칙, #185): /roi 경로와 헤더 메뉴의 "첫 카메라" 기준(C-01 목록 순서)은 화면설계서 2장에 없다
 */
function RoiIndexPage() {
  const cameras = useCameras()
  const first = cameras.data?.items[0]

  if (first != null) return <Navigate to={`/roi/${encodeURIComponent(first.camera_id)}`} replace />

  return (
    <>
      <h1 className="sr-only">ROI 설정</h1>
      <div className="flex min-h-[360px] flex-col items-center justify-center gap-4 rounded-xl border border-line2 bg-panel px-6 text-center">
        {cameras.isError ? (
          <>
            <p role="alert" className="text-sm text-ivory">
              카메라 목록을 불러오지 못했습니다.
            </p>
            <button type="button" onClick={() => void cameras.refetch()} className={outlineButton}>
              다시 시도
            </button>
          </>
        ) : cameras.data != null ? (
          <p className="text-sm text-mute">등록된 카메라가 없습니다.</p>
        ) : (
          <p className="text-sm text-mute">불러오는 중입니다.</p>
        )}
      </div>
    </>
  )
}

export default RoiIndexPage
