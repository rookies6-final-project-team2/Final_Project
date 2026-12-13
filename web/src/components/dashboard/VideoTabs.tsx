import type { VideoTab } from '../../hooks/useDashboardSelection.ts'

const TABS: { value: VideoTab; label: string }[] = [
  { value: 'live', label: '실시간' },
  { value: 'snapshot', label: '근거 스냅샷' },
  { value: 'clip', label: '구간 재생' },
]

interface VideoTabsProps {
  value: VideoTab
  onChange: (tab: VideoTab) => void
}

// 영상 탭 (화면설계서 W-01 #13, Figma 디자인 v0.3 분할 버튼). 고른 탭은 ivory 바탕
// TODO(팀 확인, #85): 높이 36px (Figma 37px)
function VideoTabs({ value, onChange }: VideoTabsProps) {
  return (
    <div role="tablist" aria-label="영상 보기" className="flex h-9 shrink-0 items-center gap-1 rounded-full border border-line2 bg-night p-1">
      {TABS.map((tab) => {
        const active = tab.value === value
        return (
          <button
            key={tab.value}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(tab.value)}
            className={`h-full rounded-full px-3 text-xs font-bold ${
              active ? 'bg-ivory text-night' : 'text-mute hover:text-ivory'
            }`}
          >
            {tab.label}
          </button>
        )
      })}
    </div>
  )
}

export default VideoTabs
