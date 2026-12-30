import type { ReactNode } from 'react'
import { StyleSheet, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { colors } from '../theme/colors'

/** 화면 맨 아래에 고정하는 버튼 자리. 내용을 스크롤해도 그대로 남는다 */
export default function BottomBar({ children }: { children: ReactNode }) {
  const insets = useSafeAreaInsets()
  return <View style={[styles.bar, { paddingBottom: insets.bottom + 12 }]}>{children}</View>
}

const styles = StyleSheet.create({
  bar: {
    paddingHorizontal: 16,
    paddingTop: 12,
    borderTopWidth: 1,
    borderTopColor: colors.line,
    backgroundColor: colors.panel,
  },
})
