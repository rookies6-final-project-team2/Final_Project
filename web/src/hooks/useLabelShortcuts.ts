import { useEffect, useRef, type RefObject } from 'react'

export interface LabelShortcutHandlers {
  /** 1: 사람 */
  onPerson: () => void
  /** 2: 오탐 */
  onFalsePositive: () => void
}

/** 글자를 입력하는 곳에 초점이 있으면 단축키를 쓰지 않는다 (기타 메모 입력칸 등) */
function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  if (target.isContentEditable) return true
  return target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement || target instanceof HTMLSelectElement
}

/**
 * W-05 단축키 1·2 (화면설계서 W-05 #6). S(건너뛰기)는 [건너뛰기]를 두지 않아 쓰지 않는다(12/17 팀 결정)
 * - scope(라벨 입력 패널) 안에 초점이 있을 때만 쓴다. 대기열·영상·필터를 조작하다 숫자를 눌러도
 *   선택이 바뀌지 않게 한다(WCAG 2.1.4 글자 단축키, #217). 항목이 바뀌면 LabelWorkspace가 패널로 초점을 옮긴다
 * - 입력칸에 초점이 있거나 Ctrl·Alt·Meta를 함께 누르면 쓰지 않는다(브라우저 단축키와 겹치지 않게)
 * - 키를 누르고 있어 반복되는 입력은 무시한다
 * - enabled가 false면(저장 중, 대기열 끝 등) 듣지 않는다
 */
export function useLabelShortcuts(
  handlers: LabelShortcutHandlers,
  scope: RefObject<HTMLElement | null>,
  enabled: boolean,
) {
  // 매 렌더 새 함수가 와도 리스너를 다시 달지 않도록 최신 값만 기억한다
  const ref = useRef(handlers)
  useEffect(() => {
    ref.current = handlers
  })

  useEffect(() => {
    if (!enabled) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.repeat || e.ctrlKey || e.altKey || e.metaKey) return
      if (!(e.target instanceof Node) || !scope.current?.contains(e.target)) return
      if (isTyping(e.target)) return
      const key = e.key.toLowerCase()
      if (key === '1') ref.current.onPerson()
      else if (key === '2') ref.current.onFalsePositive()
      else return
      e.preventDefault()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [enabled, scope])
}
