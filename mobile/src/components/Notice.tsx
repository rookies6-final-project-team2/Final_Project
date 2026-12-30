import { StyleSheet, View } from 'react-native'
import { colors } from '../theme/colors'
import AppText from './AppText'

/** 화면 내용은 그대로 두고 위쪽에 띄우는 오류 안내 */
export default function Notice({ message }: { message: string }) {
  return (
    <View accessibilityLiveRegion="polite" style={styles.box}>
      <AppText variant="label">{message}</AppText>
    </View>
  )
}

const styles = StyleSheet.create({
  box: {
    paddingHorizontal: 14,
    paddingVertical: 12,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: colors.redTintLine,
    backgroundColor: colors.redTint,
  },
})
