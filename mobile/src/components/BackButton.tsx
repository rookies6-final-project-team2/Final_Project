import { Pressable, StyleSheet, View } from 'react-native'
import { colors } from '../theme/colors'

/** 머리글의 뒤로 가기. 화살표만 보이고 화면 읽기 프로그램은 "뒤로"라고 읽는다 */
export default function BackButton({ onPress }: { onPress: () => void }) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel="뒤로"
      onPress={onPress}
      style={({ pressed }) => [styles.button, pressed && styles.pressed]}
    >
      <View style={styles.chevron} />
    </Pressable>
  )
}

const styles = StyleSheet.create({
  // 누르는 영역은 48로 두고, 화살표가 본문 왼쪽 선과 제목에 가깝도록 양옆을 당긴다
  button: {
    width: 48,
    height: 48,
    alignItems: 'center',
    justifyContent: 'center',
    marginLeft: -16,
    marginRight: -14,
  },
  pressed: { opacity: 0.6 },
  // 왼쪽 꺾쇠. 정사각형의 두 변만 그려 45도 돌린다
  chevron: {
    width: 12,
    height: 12,
    borderLeftWidth: 2,
    borderBottomWidth: 2,
    borderColor: colors.ivory,
    transform: [{ rotate: '45deg' }],
  },
})
