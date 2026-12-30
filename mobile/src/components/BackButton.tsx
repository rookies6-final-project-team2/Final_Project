import { Pressable, StyleSheet, View } from 'react-native'
import { colors } from '../theme/colors'
import AppText from './AppText'

/** 머리글의 [뒤로] */
export default function BackButton({ onPress }: { onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      style={({ pressed }) => [styles.button, pressed && styles.pressed]}
    >
      <View style={styles.chevron} />
      <AppText variant="sub">뒤로</AppText>
    </Pressable>
  )
}

const styles = StyleSheet.create({
  button: { minWidth: 48, minHeight: 48, flexDirection: 'row', alignItems: 'center', gap: 4 },
  pressed: { opacity: 0.6 },
  // 왼쪽 꺾쇠. 정사각형의 두 변만 그려 45도 돌린다
  chevron: {
    width: 10,
    height: 10,
    marginLeft: 4,
    borderLeftWidth: 2,
    borderBottomWidth: 2,
    borderColor: colors.ivory,
    transform: [{ rotate: '45deg' }],
  },
})
