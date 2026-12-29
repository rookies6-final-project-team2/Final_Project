import { useEffect, useRef, type SyntheticEvent } from 'react'

interface UnsavedChangesDialogProps {
  action: 'move' | 'logout'
  /** [이동]·[로그아웃]: 변경 내용을 버리고 옮긴다 */
  onProceed: () => void
  /** [취소]·Esc: 이 화면에 남는다 */
  onCancel: () => void
}

/**
 * 저장 안 한 변경이 있을 때 다른 화면·카메라로 옮기거나 로그아웃하기 전 확인 (W-04)
 * 모양은 출동 확인 팝업(Figma 디자인 v0.3)과 같다. 실수로 버리지 않게 [취소]에 먼저 포커스
 * TODO(임시 문구, #185): 이 팝업은 화면설계서·Figma에 없다
 */
function UnsavedChangesDialog({ action, onProceed, onCancel }: UnsavedChangesDialogProps) {
  const actionLabel = action === 'logout' ? '로그아웃' : '이동'
  const dialogRef = useRef<HTMLDialogElement>(null)
  const cancelRef = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog == null) return
    if (!dialog.open) dialog.showModal()
    cancelRef.current?.focus()
    return () => dialog.close()
  }, [])

  const onDialogCancel = (e: SyntheticEvent<HTMLDialogElement>) => {
    e.preventDefault()
    onCancel()
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="unsaved-dialog-title"
      aria-describedby="unsaved-dialog-guide"
      onCancel={onDialogCancel}
      className="m-auto w-[400px] max-w-[calc(100vw-32px)] rounded-2xl border border-line2 bg-raised p-7 text-ivory shadow-2xl backdrop:bg-night/70"
    >
      <h2 id="unsaved-dialog-title" className="text-[17px] font-bold leading-[22px] break-keep">
        저장하지 않은 변경 내용이 있습니다.
      </h2>
      <p id="unsaved-dialog-guide" className="mt-3 text-[13px] leading-4 break-keep text-mute">
        {actionLabel}하면 변경 내용이 사라집니다.
      </p>
      <div className="mt-7 flex justify-end gap-2">
        <button
          ref={cancelRef}
          type="button"
          onClick={onCancel}
          className="h-11 w-24 rounded-full border border-line2 text-sm font-bold text-ivory hover:bg-line"
        >
          취소
        </button>
        <button
          type="button"
          onClick={onProceed}
          className="h-11 w-30 rounded-full bg-ivory text-sm font-bold text-night hover:bg-ivory/85"
        >
          {actionLabel}
        </button>
      </div>
    </dialog>
  )
}

export default UnsavedChangesDialog
