import type { ReactNode } from 'react'

interface VideoFrameProps {
  /** 가운데 안내 문구. 영상·이미지를 그릴 때는 비운다 */
  message?: string
  /** 안내 문구 아래 버튼 (예: [다시 시도]) */
  action?: { label: string; onClick: () => void }
  /** 영상·이미지와 그 위에 겹쳐 올릴 표시 */
  children?: ReactNode
}

// 선택 상태 큰 영상 칸 (화면설계서 W-01 #13·#14). 실시간·근거 스냅샷·구간 재생 탭이 같은 16:9 칸을 쓴다
// 폭은 감싼 기둥(EventVideoArea)이 정하고, 높이는 16:9로 따라간다
function VideoFrame({ message, action, children }: VideoFrameProps) {
  return (
    <div className="relative aspect-video w-full overflow-hidden rounded-lg border border-line2 bg-night">
      {children}
      {message != null && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 px-4 text-center">
          <p className="text-sm text-faint">{message}</p>
          {action && (
            <button
              type="button"
              onClick={action.onClick}
              className="h-8 rounded-full border border-line2 px-4 text-xs font-bold text-ivory hover:bg-line"
            >
              {action.label}
            </button>
          )}
        </div>
      )}
    </div>
  )
}

export default VideoFrame
