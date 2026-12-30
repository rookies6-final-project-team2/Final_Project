import type { TextStyle } from 'react-native'

/**
 * 글꼴 이름은 assets/fonts의 파일 이름과 같다 (app.json의 expo-font 설정으로 앱에 넣는다)
 * 굵기마다 파일이 따로라 fontWeight 대신 fontFamily로 굵기를 정한다
 */
const fonts = {
  regular: 'Pretendard-Regular',
  medium: 'Pretendard-Medium',
  bold: 'Pretendard-Bold',
} as const

/** 글자 종류. 크기는 Figma "모바일 디자인 v0.1" 기준 */
export const textVariants = {
  /** 로그인 제목 */
  display: { fontFamily: fonts.bold, fontSize: 24, lineHeight: 34 },
  /** 출동 카드·상세의 장소 이름 */
  place: { fontFamily: fonts.bold, fontSize: 22, lineHeight: 30 },
  /** 화면 제목, 팝업 제목 */
  title: { fontFamily: fonts.bold, fontSize: 18, lineHeight: 26 },
  /** 큰 버튼 */
  action: { fontFamily: fonts.bold, fontSize: 16, lineHeight: 24 },
  /** 입력칸 글자 */
  input: { fontFamily: fonts.regular, fontSize: 16, lineHeight: 24 },
  bodyBold: { fontFamily: fonts.bold, fontSize: 15, lineHeight: 23 },
  body: { fontFamily: fonts.regular, fontSize: 15, lineHeight: 23 },
  /** 발생 시각 */
  time: { fontFamily: fonts.medium, fontSize: 14, lineHeight: 21 },
  /** 처리 완료 카드의 이벤트 종류 */
  subBold: { fontFamily: fonts.bold, fontSize: 14, lineHeight: 21 },
  sub: { fontFamily: fonts.regular, fontSize: 14, lineHeight: 21 },
  /** 카드 안 작은 제목, 작은 버튼 */
  labelBold: { fontFamily: fonts.bold, fontSize: 13, lineHeight: 20 },
  label: { fontFamily: fonts.regular, fontSize: 13, lineHeight: 20 },
  chip: { fontFamily: fonts.bold, fontSize: 12, lineHeight: 18 },
  caption: { fontFamily: fonts.regular, fontSize: 12, lineHeight: 18 },
} as const satisfies Record<string, TextStyle>

export type TextVariant = keyof typeof textVariants
