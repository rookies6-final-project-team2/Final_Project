// 대시보드 카메라 칸 채우기. 실시간 영상 2×2 격자와 이벤트 선택 상태의 썸네일 줄이 같은 규칙을 쓴다
// TODO(팀 확인, #85): 화면설계서 W-01 #1은 "2×2 / 1×2 전환"이지만 초안은 2×2 고정, 항상 4칸으로 둔다

/** 항상 그리는 칸 수 */
export const CAMERA_SLOT_COUNT = 4

/**
 * C-01 응답 순서대로 앞 칸부터 채우고, 모자라는 칸은 null(빈 타일)로 둔다
 * TODO(#85): 카메라 5대 이상은 지금 범위 밖이라 앞 4대만 보인다
 */
export function toCameraSlots<T>(cameras: readonly T[], count: number = CAMERA_SLOT_COUNT): (T | null)[] {
  return Array.from({ length: count }, (_, i) => cameras[i] ?? null)
}
