import type { Camera } from '../../types/camera.ts'

interface CameraSelectorProps {
  cameras: readonly Camera[]
  currentId: string
  onSelect: (cameraId: string) => void
}

// 카메라 선택 (화면설계서 W-04 #1, Figma 디자인 v0.3 "W-04_ROI설정")
// 카메라마다 버튼 하나. IR 카메라는 이름 뒤에 "· IR"(다른 화면과 같은 표기. 화면설계서 예시는 "(IR)"). 고른 카메라는 밝은 칸
function CameraSelector({ cameras, currentId, onSelect }: CameraSelectorProps) {
  if (cameras.length === 0) return null
  return (
    <div role="group" aria-label="카메라 선택" className="inline-flex gap-1 rounded-full border border-line2 bg-panel p-1">
      {cameras.map((camera) => {
        const active = camera.camera_id === currentId
        return (
          <button
            key={camera.camera_id}
            type="button"
            aria-pressed={active}
            onClick={() => {
              if (!active) onSelect(camera.camera_id)
            }}
            className={`h-7 rounded-full px-3 text-[13px] ${
              active ? 'bg-ivory font-bold text-night' : 'text-mute hover:text-ivory'
            }`}
          >
            {camera.name}
            {camera.is_ir && ' · IR'}
          </button>
        )
      })}
    </div>
  )
}

export default CameraSelector
