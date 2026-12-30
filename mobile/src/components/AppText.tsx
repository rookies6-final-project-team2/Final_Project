import { Text, type TextProps } from 'react-native'
import { colors } from '../theme/colors'
import { textVariants, type TextVariant } from '../theme/typography'

interface AppTextProps extends TextProps {
  variant?: TextVariant
  color?: keyof typeof colors
}

/** 앱의 모든 글자. 글꼴·크기는 variant로 정하고 색은 토큰으로만 준다. 숫자 폭은 같게 맞춘다 */
export default function AppText({ variant = 'body', color = 'ivory', style, ...rest }: AppTextProps) {
  return (
    <Text
      {...rest}
      style={[textVariants[variant], { color: colors[color], fontVariant: ['tabular-nums'] }, style]}
    />
  )
}
