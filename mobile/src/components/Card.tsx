import { StyleSheet, View, type ViewProps } from 'react-native'
import { colors } from '../theme/colors'

/** 내용을 묶는 상자. 안쪽 여백과 간격은 style로 바꿀 수 있다 */
export default function Card({ style, ...rest }: ViewProps) {
  return <View {...rest} style={[styles.card, style]} />
}

const styles = StyleSheet.create({
  card: {
    gap: 6,
    padding: 14,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: colors.line2,
    backgroundColor: colors.panel,
  },
})
