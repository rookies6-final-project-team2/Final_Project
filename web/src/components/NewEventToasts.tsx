import { useEffect, useEffectEvent, useState } from 'react'
import { typeLabel } from '../lib/eventDisplay.ts'
import { formatKst } from '../lib/time.ts'
import type { EventCreatedEventData } from '../types/stream.ts'

/**
 * 자동으로 닫히기까지의 시간. 마우스를 올리면 멈추고, 내리면 다시 센다
 * TODO(임시 규칙, #85): 자동 닫힘 시간은 문서에 없다
 */
const AUTO_CLOSE_MS = 8_000

interface NewEventToastsProps {
  /** 새 것이 앞 */
  toasts: readonly EventCreatedEventData[]
  /** camera_id → 카메라명. 없으면 camera_id를 쓴다 */
  cameraName: (cameraId: string) => string
  onView: (eventId: string) => void
  onClose: (eventId: string) => void
}

// 신규 이벤트 토스트 (화면설계서 3.2). 헤더 아래 오른쪽, 새 것이 위
// 출동 권고·그룹은 이벤트가 생기는 시점에 없으므로 표시하지 않는다
// 모양은 Figma 디자인 v0.3 W-02 "toast": 330×58, raised 배경, 빨간 테두리 1px(왼쪽은 3px), 모서리 12
// 왼쪽에 "신규 이벤트"(빨강 13 굵게)와 "카메라명 · 유형 · MM-DD HH:mm:ss"(11.5 mute), 오른쪽 같은 줄에 [보기](28px)·✕
// TODO(팀 확인, #85): Figma 테두리 색은 #ff5d5d 45%로 테마 토큰에 없다. 가장 가까운 red 토큰 45%로 쓴다
function NewEventToasts({ toasts, cameraName, onView, onClose }: NewEventToastsProps) {
  if (toasts.length === 0) return null
  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed top-[76px] right-6 z-40 flex w-[330px] flex-col gap-2"
    >
      {toasts.map((toast) => (
        <NewEventToast
          key={toast.event_id}
          toast={toast}
          cameraName={cameraName(toast.camera_id)}
          onView={() => onView(toast.event_id)}
          onClose={() => onClose(toast.event_id)}
        />
      ))}
    </div>
  )
}

interface NewEventToastProps {
  toast: EventCreatedEventData
  cameraName: string
  onView: () => void
  onClose: () => void
}

function NewEventToast({ toast, cameraName, onView, onClose }: NewEventToastProps) {
  const [paused, setPaused] = useState(false)
  // onClose는 렌더마다 새로 만들어지므로, 시간은 처음 뜰 때와 마우스를 내릴 때만 다시 센다
  const close = useEffectEvent(onClose)

  useEffect(() => {
    if (paused) return
    const timer = setTimeout(() => close(), AUTO_CLOSE_MS)
    return () => clearTimeout(timer)
  }, [paused])

  const detail = `${cameraName} · ${typeLabel(toast.type)} · ${formatKst(toast.started_at)}`

  return (
    <div
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      className="flex min-h-[58px] items-center rounded-xl border border-l-3 border-red/45 bg-raised py-2.5 pr-2 pl-[9px] shadow-xl"
    >
      <div className="min-w-0 flex-1">
        <p className="text-[13px] leading-4 font-bold text-type-alert">신규 이벤트</p>
        {/* 한 줄로 두고 길면 말줄임, 전체 문구는 title로 */}
        <p title={detail} className="mt-[5px] truncate text-[11.5px] leading-[14px] text-mute">
          {detail}
        </p>
      </div>
      <button
        type="button"
        onClick={onView}
        className="ml-3 h-7 shrink-0 rounded-full border border-line2 bg-raised px-[15px] text-[13px] font-medium text-ivory hover:bg-line"
      >
        보기
      </button>
      <button
        type="button"
        aria-label="알림 닫기"
        onClick={onClose}
        className="ml-1.5 flex size-7 shrink-0 items-center justify-center rounded-full text-[13.5px] text-faint hover:bg-line hover:text-ivory"
      >
        ✕
      </button>
    </div>
  )
}

export default NewEventToasts
