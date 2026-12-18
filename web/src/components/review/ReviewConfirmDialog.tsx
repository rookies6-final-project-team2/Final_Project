import { useEffect, useMemo, useRef, type KeyboardEvent, type SyntheticEvent } from 'react'
import { useReviewDecision, type ReviewKind } from '../../hooks/useReviewDecision.ts'
import { UNSUPPORTED_MESSAGE } from '../../lib/apiErrorMessage.ts'
import { summarizeTargets, type ReviewTarget } from '../../lib/reviewTargets.ts'
import ReviewTargetSummary from './ReviewTargetSummary.tsx'

interface ReviewConfirmDialogProps {
  kind: ReviewKind
  /** 팝업을 연 순간의 체크한 이벤트. 처리 중 목록이 바뀌어도 이 목록으로 보낸다 */
  targets: readonly ReviewTarget[]
  /** 취소·닫기, 또는 처리에 성공해 목록을 다시 불러온 뒤 */
  onClose: () => void
}

const COPY: Record<ReviewKind, { title: string; guide: (n: number) => string; confirm: string }> = {
  // 화면설계서 W-01 #18·#20, 7장
  dispatch: {
    title: '출동하시겠습니까?',
    guide: (n) => `선택한 ${n}건에 대해 출동 요원 1명에게 알림을 보냅니다.`,
    confirm: '출동',
  },
  // 화면설계서 W-01 #22·#24, 7장
  reject: {
    title: '출동 안 함으로 처리하시겠습니까?',
    guide: (n) => `선택한 ${n}건을 출동 안 함으로 처리합니다. 처리 후에는 변경할 수 없습니다.`,
    confirm: '출동 안 함',
  },
}

/** 화면설계서 W-01 #21·#25, 6장 "이미 판단됨", 7장 */
const CONFLICT_MESSAGE = '다른 관제 요원이 이미 처리했습니다.'
/**
 * 화면설계서 W-01 #25 (네트워크·5xx)
 * TODO(임시 규칙, #85): #21(출동)에는 실패 문구가 없어 #25 문구를 같이 쓴다
 */
const FAILED_MESSAGE = '처리하지 못했습니다. 다시 시도하십시오.'

/**
 * 출동 / 출동 안 함 확인 팝업 (화면설계서 3.5, W-01 #18~#25). W-01과 W-03(관제 판단 카드)이 함께 쓴다
 * - 체크한 이벤트를 D-01 / D-02 한 번으로 보낸다(전부 처리 또는 전부 미처리, 12/10). 일부 실패 결과 화면은 없다
 * - Enter 확인, Esc 취소. 처리 중에는 버튼·Enter·Esc를 막는다
 * - 실패하면 닫지 않고 팝업 안에 안내한다
 *   TODO(임시 규칙, #85): 네트워크·5xx면 확인 버튼이 [다시 시도]로 바뀐다(6장 [다시 시도]).
 *   409나 백엔드 미구현(404 NOT_FOUND, 405 METHOD_NOT_ALLOWED)이면 다시 시도할 수 없으므로 확인 버튼을 숨기고 [취소]를 [닫기]로 바꾼다
 * - 브라우저 <dialog> 모달: 바깥 클릭·포커스 이동을 막고, 닫으면 연 버튼으로 포커스가 돌아간다
 * Figma 디자인 v0.3 "W-01_대시보드_안A_출동확정"·"출동안함확인": 폭 400, 안쪽 여백 약 28, 버튼 높이 44(취소 96 · 확인 120)
 */
function ReviewConfirmDialog({ kind, targets, onClose }: ReviewConfirmDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const confirmRef = useRef<HTMLButtonElement>(null)
  const cancelRef = useRef<HTMLButtonElement>(null)
  const { submit, isPending, failure } = useReviewDecision(kind)

  const copy = COPY[kind]
  const summary = useMemo(() => summarizeTargets(targets), [targets])
  const eventIds = useMemo(() => targets.map((t) => t.event_id), [targets])
  /** 다시 시도해도 같은 결과라 [닫기]만 남기는 실패 (409, 백엔드 미구현) */
  const closeOnly = failure === 'conflict' || failure === 'unsupported'
  const canConfirm = !isPending && !closeOnly && eventIds.length > 0

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog == null) return
    if (!dialog.open) dialog.showModal()
    confirmRef.current?.focus()
    return () => dialog.close()
  }, [])

  // 409·미구현으로 확인 버튼이 사라지면 포커스를 [닫기]로 옮긴다 (팝업 안에 포커스를 둔다)
  useEffect(() => {
    if (closeOnly) cancelRef.current?.focus()
  }, [closeOnly])

  const confirm = () => {
    if (!canConfirm) return
    submit(eventIds, { onSuccess: onClose })
  }

  const cancel = () => {
    if (!isPending) onClose()
  }

  // 대시보드의 ↑/↓·Esc 단축키가 함께 동작하지 않도록 처리한 키는 preventDefault (DashboardPage는 defaultPrevented면 넘긴다)
  const onKeyDown = (e: KeyboardEvent<HTMLDialogElement>) => {
    if (e.nativeEvent.isComposing) return
    if (e.key === 'Escape') {
      e.preventDefault()
      cancel()
    } else if (e.key === 'Enter') {
      // TODO(임시 규칙, #85): [취소]·[닫기]에 포커스가 있으면 Enter는 그 버튼을 누른다 (되돌릴 수 없는 처리를 실수로 하지 않게)
      if (e.target instanceof HTMLElement && e.target.dataset.role === 'cancel') return
      e.preventDefault()
      confirm()
    } else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      e.preventDefault()
    }
  }

  // 브라우저가 Esc 등으로 직접 닫으려 할 때도 같은 규칙(처리 중에는 닫지 않음)을 쓴다
  const onCancel = (e: SyntheticEvent<HTMLDialogElement>) => {
    e.preventDefault()
    cancel()
  }

  const message =
    failure === 'conflict'
      ? CONFLICT_MESSAGE
      : failure === 'unsupported'
        ? UNSUPPORTED_MESSAGE
        : failure === 'failed'
          ? FAILED_MESSAGE
          : null
  const confirmLabel = isPending ? '처리 중…' : failure === 'failed' ? '다시 시도' : copy.confirm
  const confirmClass =
    kind === 'dispatch'
      ? 'bg-red-fill text-ivory hover:bg-red-fill/85'
      : 'bg-ivory text-night hover:bg-ivory/85'

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="review-dialog-title"
      aria-describedby="review-dialog-guide"
      aria-busy={isPending}
      onKeyDown={onKeyDown}
      onCancel={onCancel}
      className="m-auto w-[400px] max-w-[calc(100vw-32px)] rounded-2xl border border-line2 bg-raised p-7 text-ivory shadow-2xl backdrop:bg-night/70"
    >
      <h2 id="review-dialog-title" className="text-[17px] font-bold leading-[22px] break-keep">
        {copy.title}
      </h2>
      <div className="mt-4.5">
        <ReviewTargetSummary summary={summary} />
      </div>
      <p id="review-dialog-guide" className="mt-3 text-[13px] leading-4 break-keep text-mute">
        {copy.guide(summary.count)}
      </p>
      {message && (
        <p role="alert" className="mt-3 text-[13px] font-medium leading-4 break-keep text-type-alert">
          {message}
        </p>
      )}
      {/*
        처리 중에는 disabled 대신 aria-disabled로 막는다.
        disabled면 포커스가 팝업 밖(body)으로 빠져 Enter·↑/↓가 대시보드 단축키로 넘어간다
      */}
      <div className="mt-7 flex justify-end gap-2">
        <button
          ref={cancelRef}
          type="button"
          data-role="cancel"
          aria-disabled={isPending}
          onClick={cancel}
          className="h-11 w-24 rounded-full border border-line2 text-sm font-bold text-ivory hover:bg-line aria-disabled:cursor-not-allowed aria-disabled:opacity-40"
        >
          {closeOnly ? '닫기' : '취소'}
        </button>
        {!closeOnly && (
          <button
            ref={confirmRef}
            type="button"
            aria-disabled={!canConfirm}
            onClick={confirm}
            className={`h-11 w-30 rounded-full text-sm font-bold aria-disabled:cursor-not-allowed aria-disabled:opacity-60 ${confirmClass}`}
          >
            {confirmLabel}
          </button>
        )}
      </div>
    </dialog>
  )
}

export default ReviewConfirmDialog
