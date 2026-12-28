import type { ReactNode } from 'react'

interface DetailCardProps {
  /** 카드 제목. aria-labelledby에 쓸 id */
  titleId: string
  title: string
  /** 제목 오른쪽 칩 등 */
  badge?: ReactNode
  /** 화면이 낮을 때 위아래 안쪽 여백을 줄인다. 카드 4개가 한 열에 쌓이는 W-03에서 쓴다 */
  dense?: boolean
  children: ReactNode
}

// W-03 오른쪽 정보 카드 공통 틀 (Figma 디자인 v0.3 "W-03_이벤트상세": 패널 배경, 테두리, 둥근 모서리, 제목 14 Bold)
export function DetailCard({ titleId, title, badge, dense = false, children }: DetailCardProps) {
  return (
    <section
      aria-labelledby={titleId}
      className={`flex flex-col gap-3.5 rounded-xl border border-line2 bg-panel px-[18px] ${dense ? 'py-3 screen-tall:py-4' : 'py-4'}`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <h2 id={titleId} className="text-sm font-bold text-ivory">
          {title}
        </h2>
        {badge}
      </div>
      {children}
    </section>
  )
}

export interface InfoRow {
  label: string
  value: ReactNode
  /** 값이 안내 문구(생성 중·— 등)면 흐리게 */
  muted?: boolean
}

// 이름 · 값 줄 목록 (이벤트 정보, 관제 판단, 출동 정보)
export function InfoRows({ rows }: { rows: InfoRow[] }) {
  return (
    <dl className="grid grid-cols-[96px_minmax(0,1fr)] gap-x-4 gap-y-2.5 screen-tall:gap-y-3.5 text-[13px] leading-[18px]">
      {rows.map((row) => (
        <div key={row.label} className="contents">
          <dt className="text-faint">{row.label}</dt>
          <dd className={`break-keep tabular-nums ${row.muted ? 'text-mute' : 'text-ivory'}`}>{row.value}</dd>
        </div>
      ))}
    </dl>
  )
}
