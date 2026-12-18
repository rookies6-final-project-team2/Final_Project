import { useCallback, useState } from 'react'

/** 처리할 이벤트 그룹 (확인 필요 = NORMAL, 오탐 의심 = LOW) */
export type PendingGroupKey = 'needCheck' | 'suspected'

export type PendingGroupCollapsed = Readonly<Record<PendingGroupKey, boolean>>

const STORAGE_KEY = 'dashboard.pendingGroupCollapsed'
const DEFAULT: PendingGroupCollapsed = { needCheck: false, suspected: false }

function load(): PendingGroupCollapsed {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    if (raw == null) return DEFAULT
    const saved = JSON.parse(raw) as Partial<Record<PendingGroupKey, unknown>>
    return { needCheck: saved.needCheck === true, suspected: saved.suspected === true }
  } catch {
    // 저장소를 쓸 수 없거나 값이 깨졌으면 기본값(둘 다 펼침)
    return DEFAULT
  }
}

/**
 * 처리할 이벤트 그룹 접기·펼치기 (W-01)
 * 기본은 둘 다 펼침. 대시보드를 벗어났다 돌아와도 유지하도록 sessionStorage에 둔다(탭을 닫으면 초기화)
 * TODO(임시 규칙, #85): 그룹 접기는 문서에 없음
 */
export function usePendingGroupCollapse() {
  const [collapsed, setCollapsed] = useState<PendingGroupCollapsed>(load)

  const toggle = useCallback((key: PendingGroupKey) => {
    setCollapsed((prev) => {
      const next = { ...prev, [key]: !prev[key] }
      try {
        sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next))
      } catch {
        // 저장하지 못해도 이번 화면에서는 접기·펼치기가 동작한다
      }
      return next
    })
  }, [])

  return { collapsed, toggle }
}
