import { useId, type Ref } from 'react'
import type { SaveLabelFailure } from '../../hooks/useSaveLabel.ts'
import { UNSUPPORTED_MESSAGE } from '../../lib/apiErrorMessage.ts'
import {
  FALSE_POSITIVE_TYPES,
  VLM_COMPARISON_TEXT,
  canSaveDraft,
  chooseFalsePositiveType,
  chooseLabel,
  showsMemo,
  type LabelDraft,
  type VlmComparison,
} from '../../lib/labelReview.ts'
import type { OperatorLabel } from '../../types/event.ts'

interface LabelInputPanelProps {
  draft: LabelDraft
  onDraftChange: (draft: LabelDraft) => void
  /** 선택한 라벨과 VLM 판정 비교. 고르기 전이거나 E-02를 받기 전이면 null */
  comparison: VlmComparison | null
  saving: boolean
  failure: SaveLabelFailure | null
  /** invalid일 때 보여 줄 서버 message */
  failureMessage: string | null
  onSave: () => void
  /** 단축키 범위이자 항목이 바뀔 때 초점을 옮길 곳 (LabelWorkspace) */
  ref?: Ref<HTMLElement>
}

/** 화면설계서 6장 "서버 오류" */
const SERVER_ERROR_MESSAGE = '일시적인 오류가 발생했습니다. 다시 시도하십시오.'

/**
 * 선택지 문구 (화면설계서 W-05 #6 "[1 사람] · [2 오탐]")
 * 아래 설명은 Figma "W-05_라벨 검토" 문구
 */
const LABEL_OPTIONS: { value: OperatorLabel; key: string; title: string; description: string }[] = [
  { value: 'PERSON', key: '1', title: '사람', description: '사람이 맞음' },
  { value: 'FALSE_POSITIVE', key: '2', title: '오탐', description: '사람이 아닌 것을 사람으로 탐지함' },
]

/** VLM 비교 상자 색. 칩(toneChipClass)과 같은 색을 바탕만 옅게 쓴다 */
const comparisonBoxClass = {
  green: 'border-green/40 bg-green/10 text-green',
  amber: 'border-amber/40 bg-amber/10 text-amber',
  ivory: 'border-line2 bg-raised text-ivory',
  gray: 'border-line2 bg-raised text-mute',
  red: 'border-red/40 bg-red/10 text-type-alert',
} as const

// 라벨 입력 (화면설계서 W-05 #6~#10, 7장 "라벨 검토 질문"·"기타 메모 입력칸", Figma "W-05_라벨 검토"·"_기타 선택")
// - [1 사람]·[2 오탐] (단축키는 이 패널 안에 초점이 있을 때만, useLabelShortcuts), 오탐이면 원인 칩 1개 필수, 기타일 때만 메모 입력칸
// - VLM 판정과 일치·불일치 (결과가 없으면 안내 문구)
// - [저장](저장 뒤 다음 미입력 항목으로 옮김). 오탐인데 원인을 안 고르면 저장 비활성. 저장 실패는 버튼 위에 안내
// - [건너뛰기 S]는 두지 않는다(12/17 팀 결정)
function LabelInputPanel({
  draft,
  onDraftChange,
  comparison,
  saving,
  failure,
  failureMessage,
  onSave,
  ref,
}: LabelInputPanelProps) {
  const titleId = useId()
  const causeId = useId()
  const memoId = useId()
  const errorText =
    failure === 'invalid'
      ? (failureMessage ?? SERVER_ERROR_MESSAGE)
      : failure === 'unsupported'
        ? UNSUPPORTED_MESSAGE
        : failure === 'failed'
          ? SERVER_ERROR_MESSAGE
          : null

  return (
    <section
      ref={ref}
      tabIndex={-1}
      aria-labelledby={titleId}
      className="flex h-full flex-col gap-5 rounded-xl border border-line2 bg-panel px-[18px] py-5 focus-visible:outline-2 focus-visible:outline-ivory"
    >
      <div className="flex flex-col gap-2">
        <h2 id={titleId} className="text-lg font-bold text-ivory">
          이 탐지는 사람인가요?
        </h2>
        <p className="text-[13px] leading-relaxed text-mute">
          탐지 박스가 사람인지 선택하십시오. 출동 필요 여부와는 무관합니다.
        </p>
      </div>

      <div role="radiogroup" aria-labelledby={titleId} className="flex flex-col gap-2.5">
        {LABEL_OPTIONS.map((option) => {
          const selected = draft.label === option.value
          return (
            <button
              key={option.value}
              type="button"
              role="radio"
              aria-checked={selected}
              aria-keyshortcuts={option.key}
              onClick={() => onDraftChange(chooseLabel(draft, option.value))}
              className={`flex items-center gap-4 rounded-xl border px-4 py-3 text-left ${
                selected ? 'border-ivory bg-raised ring-1 ring-ivory' : 'border-line2 hover:bg-raised/60'
              }`}
            >
              <span className="w-3 text-sm text-mute tabular-nums">{option.key}</span>
              <span className="flex flex-col gap-0.5">
                <span className="text-[15px] font-bold text-ivory">{option.title}</span>
                <span className="text-xs text-mute">{option.description}</span>
              </span>
            </button>
          )
        })}
      </div>

      {draft.label === 'FALSE_POSITIVE' && (
        <div className="flex flex-col gap-2.5">
          <p id={causeId} className="text-[13px] font-bold text-ivory">
            오탐 원인 <span className="font-normal text-faint">(오탐일 때 필수)</span>
          </p>
          <div role="radiogroup" aria-labelledby={causeId} className="flex flex-wrap gap-2">
            {FALSE_POSITIVE_TYPES.map((type) => {
              const selected = draft.falsePositiveType === type.value
              return (
                <button
                  key={type.value}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  onClick={() => onDraftChange(chooseFalsePositiveType(draft, type.value))}
                  className={`h-8 rounded-full border px-3 text-[13px] ${
                    selected ? 'border-ivory bg-ivory font-bold text-night' : 'border-line2 text-mute hover:text-ivory'
                  }`}
                >
                  {type.label}
                </button>
              )
            })}
          </div>
          {showsMemo(draft) && (
            <>
              <label htmlFor={memoId} className="sr-only">
                기타 오탐 원인 메모
              </label>
              <input
                id={memoId}
                type="text"
                value={draft.memo}
                onChange={(e) => onDraftChange({ ...draft, memo: e.target.value })}
                placeholder="기타 오탐 원인 입력 (예: 진열대 위 인형)"
                className="h-10 rounded-lg border border-field-line bg-night px-3 text-[13px] text-ivory placeholder:text-faint focus:border-ivory focus:outline-none"
              />
            </>
          )}
        </div>
      )}

      {comparison != null && (
        <p
          role="status"
          className={`rounded-lg border px-3.5 py-3 text-[13px] ${comparisonBoxClass[VLM_COMPARISON_TEXT[comparison].tone]}`}
        >
          {VLM_COMPARISON_TEXT[comparison].label}
        </p>
      )}

      <div className="mt-auto flex flex-col gap-2.5">
        {errorText != null && (
          <p role="alert" className="text-[13px] text-type-alert">
            {errorText}
          </p>
        )}
        <button
          type="button"
          onClick={onSave}
          disabled={saving || !canSaveDraft(draft)}
          className="h-11 rounded-full bg-ivory text-sm font-bold text-night hover:bg-ivory/85 disabled:cursor-not-allowed disabled:opacity-40"
        >
          {saving ? '저장 중…' : '저장'}
        </button>
      </div>
    </section>
  )
}

export default LabelInputPanel
