/**
 * 색 토큰. 관제 웹의 테마(web/src/index.css)와 같은 값을 쓴다 (화면설계서 4.1)
 * 컴포넌트에는 hex를 직접 쓰지 않는다
 */
export const colors = {
  // 배경·선
  night: '#0b1120',
  panel: '#131a2a',
  raised: '#1a2234',
  line: '#232c40',
  line2: '#2e3850',
  /** 입력칸 테두리. 주변 배경 대비 3:1 이상 (WCAG 1.4.11) */
  fieldLine: '#66728e',

  // 글자
  ivory: '#e9edf5',
  mute: '#97a1b5',

  // 강조
  /** 점·테두리에 쓴다. 글자는 typeAlert를 쓴다 */
  red: '#f04b4b',
  /** 빨강을 채운 배지 바탕. ivory 글자와 대비 4.5:1 이상 */
  redFill: '#c83030',
  green: '#4cc38a',
  /** 빨강 글자. 옅은 빨강 바탕에서도 대비 4.5:1 이상 */
  typeAlert: '#ff7a7a',

  // 옅은 바탕(10%)과 테두리(60%)
  redTint: 'rgba(240, 75, 75, 0.1)',
  redTintLine: 'rgba(240, 75, 75, 0.6)',
  greenTint: 'rgba(76, 195, 138, 0.1)',
  greenTintLine: 'rgba(76, 195, 138, 0.6)',

  // 사진 위에 덮는 night
  nightShade35: 'rgba(11, 17, 32, 0.35)',
  nightShade10: 'rgba(11, 17, 32, 0.1)',
  /** 사진 위 글자 바탕. 밝은 사진에서도 ivory 글자와 대비 4.5:1 이상 */
  nightShade80: 'rgba(11, 17, 32, 0.8)',

  /** 팝업 뒤를 덮는 색 */
  dim: 'rgba(0, 0, 0, 0.65)',
} as const
