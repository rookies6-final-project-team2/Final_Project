import { useSyncExternalStore } from 'react'

const STORAGE_KEY = 'dashboard.liveRoiVisible'
/** 기본은 켬 (화면설계서 W-01 #4 "ROI 다각형(점선)") */
const DEFAULT_VISIBLE = true

const listeners = new Set<() => void>()

function load(): boolean {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    return raw == null ? DEFAULT_VISIBLE : raw === 'true'
  } catch {
    // 저장소를 쓸 수 없으면 기본값
    return DEFAULT_VISIBLE
  }
}

let visible = load()

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

function setLiveRoiVisible(next: boolean): void {
  visible = next
  try {
    sessionStorage.setItem(STORAGE_KEY, String(next))
  } catch {
    // 저장하지 못해도 이번 화면에서는 켜고 끌 수 있다
  }
  listeners.forEach((listener) => listener())
}

/**
 * 대시보드 실시간 영상 ROI 표시 켜기·끄기 (화면설계서 W-01 #1 "ROI 표시 토글")
 * 카메라 타일(#4), 이벤트 선택 상태의 큰 영상(#14), 카메라 크게 보기가 같은 값을 쓴다. 토글은 세 머리줄 모두에 있다(LiveRoiToggle)
 * 대시보드를 벗어났다 돌아와도 유지하도록 sessionStorage에 둔다(탭을 닫으면 초기화). 기본은 켬
 * TODO(임시 규칙, #85): 토글 기본값과 유지 방식은 화면설계서에 없다
 */
export function useLiveRoiVisible() {
  const value = useSyncExternalStore(subscribe, () => visible)
  return [value, setLiveRoiVisible] as const
}
