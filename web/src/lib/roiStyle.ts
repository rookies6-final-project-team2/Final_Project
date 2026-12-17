/**
 * ROI 다각형 모양. W-04 편집 캔버스와 W-01 실시간 영상(타일·큰 영상) ROI 표시가 같이 쓴다
 * 대시보드 ROI는 W-04의 "고르지 않은 ROI"와 똑같이 보인다. 여기 값을 바꾸면 두 화면이 함께 바뀐다
 * - 선은 강조색(amber), 아래에 반투명 어두운 바깥선을 깔아 밝은 바닥·IR 영상 모두에서 보이게 한다
 * - 바깥선은 점선이어도 끊지 않아 점선 틈에서도 바탕과 구분된다
 * Tailwind가 찾을 수 있게 클래스 이름은 문자열 그대로 적는다
 */

/** 선 두께(px). 그리는 중인 점선은 고르지 않은 ROI와 같다 */
export const ROI_STROKE_SELECTED = 1.5
export const ROI_STROKE_NORMAL = 1
/** 어두운 바깥선은 선보다 이만큼 두껍다(px) */
export const ROI_HALO_EXTRA = 1
/** 고르지 않은 ROI·그리는 중인 선의 점선 간격 (1px 선에 맞춰 짧게) */
export const ROI_DASH = '6 4'

export const ROI_STROKE_CLASS = 'stroke-amber'
export const ROI_HALO_CLASS = 'stroke-night/60'

/** 안쪽 채움. 화면 전체(roi-full)는 영상 전체가 덮이므로 채우지 않는다(W-04에서 고르면 아주 옅게) */
export function roiFillClass(selected: boolean, full: boolean): string {
  if (full) return selected ? 'fill-amber/5' : 'fill-transparent'
  return selected ? 'fill-amber/35' : 'fill-amber/25'
}
