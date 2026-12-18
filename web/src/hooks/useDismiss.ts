import { useEffect, type RefObject } from 'react'

/** 열려 있을 때 ref 바깥을 누르면 onDismiss. 드롭다운·기간 선택 등 펼치는 요소가 함께 쓴다 */
export function useDismiss(
  ref: RefObject<HTMLElement | null>,
  open: boolean,
  onDismiss: () => void,
) {
  useEffect(() => {
    if (!open) return
    const onMouseDown = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) onDismiss()
    }
    document.addEventListener('mousedown', onMouseDown)
    return () => document.removeEventListener('mousedown', onMouseDown)
  }, [ref, open, onDismiss])
}
