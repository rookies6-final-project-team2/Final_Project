import { Pressable, StyleSheet, type StyleProp, type ViewStyle } from 'react-native'
import { colors } from '../theme/colors'
import AppText from './AppText'

interface ButtonProps {
  label: string
  onPress: () => void
  /** primary: 화면의 주 동작(밝은 바탕), outline: 취소·보조 동작(테두리) */
  kind?: 'primary' | 'outline'
  /** large: 폭을 채우는 큰 버튼(52), medium: 팝업 버튼(48), small: 글자가 작은 버튼(48) */
  size?: 'large' | 'medium' | 'small'
  disabled?: boolean
  style?: StyleProp<ViewStyle>
}

/** 둥근 버튼. 누르는 영역은 모두 48 이상 */
export default function Button({
  label,
  onPress,
  kind = 'primary',
  size = 'large',
  disabled = false,
  style,
}: ButtonProps) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [
        styles.base,
        styles[size],
        styles[kind],
        pressed && (kind === 'primary' ? styles.primaryPressed : styles.outlinePressed),
        disabled && styles.disabled,
        style,
      ]}
    >
      <AppText
        variant={size === 'small' ? 'labelBold' : 'action'}
        color={kind === 'primary' ? 'night' : 'ivory'}
      >
        {label}
      </AppText>
    </Pressable>
  )
}

const styles = StyleSheet.create({
  // 글자를 크게 설정한 휴대폰에서 잘리지 않게 높이는 최소값으로 둔다
  base: { alignItems: 'center', justifyContent: 'center', borderRadius: 999 },
  large: { minHeight: 52, paddingHorizontal: 24 },
  medium: { minHeight: 48, paddingHorizontal: 20 },
  small: { minHeight: 48, paddingHorizontal: 16 },
  primary: { backgroundColor: colors.ivory },
  outline: { borderWidth: 1, borderColor: colors.line2 },
  primaryPressed: { opacity: 0.85 },
  outlinePressed: { backgroundColor: colors.line },
  disabled: { opacity: 0.5 },
})
