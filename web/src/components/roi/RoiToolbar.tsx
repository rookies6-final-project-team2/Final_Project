import { panelCardClass } from './roiFormStyles.ts'

/** 캔버스 도구: 고르기 / 새 ROI 그리기 / 꼭짓점 편집 */
export type CanvasMode = 'select' | 'draw' | 'edit'

interface RoiToolbarProps {
  mode: CanvasMode
  canEditVertices: boolean
  canDelete: boolean
  canUndo: boolean
  /** 오른쪽 안내 문구. 없으면 비운다 */
  hint: string | null
  /** 안내 대신 보일 경고 (예: 꼭짓점 최소 개수) */
  warning: string | null
  /** 맨 오른쪽 정지 화면 [새로 고침]. null이면 버튼을 숨긴다(실시간 영상이 없을 때) */
  refresh: { disabled: boolean; onClick: () => void } | null
  onModeChange: (mode: CanvasMode) => void
  onDelete: () => void
  onUndo: () => void
}

const buttonBase =
  'h-8 rounded-full border px-4 text-[13px] font-bold disabled:cursor-not-allowed disabled:opacity-40'
const buttonIdle = 'border-line2 text-ivory hover:bg-line'
const buttonActive = 'border-ivory bg-ivory text-night'

// 편집 도구 (화면설계서 W-04 #2, Figma 디자인 v0.3 "W-04_ROI설정")
// [새 ROI 그리기] · [꼭짓점 편집]은 켜고 끄는 버튼(다시 누르면 고르기로), [ROI 삭제] · [되돌리기]는 바로 실행
// 오른쪽: 그리기·꼭짓점 편집 안내(또는 경고)와 정지 화면 [새로 고침]
function RoiToolbar({
  mode,
  canEditVertices,
  canDelete,
  canUndo,
  hint,
  warning,
  refresh,
  onModeChange,
  onDelete,
  onUndo,
}: RoiToolbarProps) {
  const toggle = (target: CanvasMode) => onModeChange(mode === target ? 'select' : target)

  return (
    <div className={`flex h-[54px] items-center gap-2 px-3 ${panelCardClass}`}>
      <button
        type="button"
        aria-pressed={mode === 'draw'}
        onClick={() => toggle('draw')}
        className={`${buttonBase} ${mode === 'draw' ? buttonActive : buttonIdle}`}
      >
        새 ROI 그리기
      </button>
      <span aria-hidden className="mx-1 h-5 w-px bg-line2" />
      <button
        type="button"
        aria-pressed={mode === 'edit'}
        disabled={!canEditVertices}
        onClick={() => toggle('edit')}
        className={`${buttonBase} ${mode === 'edit' ? buttonActive : buttonIdle}`}
      >
        꼭짓점 편집
      </button>
      <button type="button" disabled={!canDelete} onClick={onDelete} className={`${buttonBase} ${buttonIdle}`}>
        ROI 삭제
      </button>
      <button type="button" disabled={!canUndo} onClick={onUndo} className={`${buttonBase} ${buttonIdle}`}>
        되돌리기
      </button>
      <p
        role="status"
        aria-live="polite"
        className={`ml-auto min-w-0 truncate pl-3 text-xs ${warning != null ? 'text-amber' : 'text-faint'}`}
      >
        {warning ?? hint}
      </p>
      {/* TODO(임시 문구, #185): 정지 화면 [새로 고침]은 화면설계서·Figma에 없다 */}
      {refresh != null && (
        <button
          type="button"
          disabled={refresh.disabled}
          onClick={refresh.onClick}
          className={`${buttonBase} ${buttonIdle} shrink-0`}
        >
          새로 고침
        </button>
      )}
    </div>
  )
}

export default RoiToolbar
