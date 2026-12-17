import { useLiveRoiVisible } from '../../hooks/useLiveRoiVisible.ts'
import { Toggle } from '../roi/RoiFormControls.tsx'

interface LiveRoiToggleProps {
  /** 머리줄 안 배치용 클래스 (예: ml-auto) */
  className?: string
}

// 실시간 영상 ROI 표시 켜기·끄기 (화면설계서 W-01 #1 "ROI 표시 토글")
// 선택 없음·이벤트 선택·카메라 크게 보기 머리줄에 같은 스위치를 두고, 셋 다 같은 값(useLiveRoiVisible)을 바꾼다
// TODO(임시 규칙, #185): 화면설계서는 선택 없음 머리줄(#1)에만 토글이 있다. 이벤트 선택·카메라 크게 보기에도 둠
function LiveRoiToggle({ className = '' }: LiveRoiToggleProps) {
  const [visible, setVisible] = useLiveRoiVisible()
  return (
    <span className={`flex shrink-0 items-center gap-2 text-[13px] text-mute ${className}`}>
      <span aria-hidden>ROI 표시</span>
      <Toggle checked={visible} onChange={setVisible} label="ROI 표시" />
    </span>
  )
}

export default LiveRoiToggle
