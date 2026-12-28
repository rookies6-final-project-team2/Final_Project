import { cameraStatusDisplay } from '../../lib/cameraDisplay.ts'
import type { Tone } from '../../lib/eventDisplay.ts'
import type { Camera } from '../../types/camera.ts'

/** 상태 점 색. 카메라 상태 매핑(화면설계서 4.3 camera.status)의 tone을 따른다 */
const DOT_CLASS: Record<Tone, string> = {
  red: 'bg-red',
  amber: 'bg-amber',
  green: 'bg-green',
  ivory: 'bg-ivory',
  gray: 'bg-mute',
}

interface CameraNameChipProps {
  camera: Pick<Camera, 'name' | 'camera_id' | 'is_ir' | 'status'>
}

// 타일의 카메라 이름 칩 (Figma 디자인 v0.3): 상태 점 + 카메라명(굵게) + camera_id(흐리게) + IR이면 "· IR"
// 영상 위에 겹쳐 올리므로 반투명 night 바탕으로 영상 위에서도 읽히게 한다
// 상태 문구는 점 색으로만 보이므로 화면 읽기 프로그램용 글자로 함께 둔다
function CameraNameChip({ camera }: CameraNameChipProps) {
  const status = cameraStatusDisplay(camera.status)
  return (
    <span
      title={status.label}
      className="inline-flex h-[26px] min-w-0 items-center gap-1.5 rounded-full border border-line2 bg-night/75 px-2.5 text-xs backdrop-blur-sm"
    >
      <span aria-hidden className={`size-2 shrink-0 rounded-full ${DOT_CLASS[status.tone]}`} />
      {/* 썸네일 버튼 이름에 쓰이므로 사이에 공백 글자를 둔다(화면에는 gap만 보임) */}
      <span className="sr-only">{status.label}</span>{' '}
      <span className="truncate font-bold text-ivory">{camera.name}</span>{' '}
      <span className="shrink-0 text-mute">{camera.camera_id}</span>
      {camera.is_ir && <span className="shrink-0 text-mute"> · IR</span>}
    </span>
  )
}

export default CameraNameChip
