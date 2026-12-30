import type { ReactNode } from 'react'
import { StyleSheet, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { colors } from '../theme/colors'

interface HeaderProps {
  children: ReactNode
  /** 머리글 줄 아래에 붙는 것 (탭) */
  below?: ReactNode
}

/** 화면 위쪽 머리글. 휴대폰 상태 표시줄 자리까지 같은 색으로 채운다 */
export default function Header({ children, below }: HeaderProps) {
  const insets = useSafeAreaInsets()
  return (
    <View style={[styles.header, { paddingTop: insets.top }]}>
      <View style={styles.row}>{children}</View>
      {below}
    </View>
  )
}

const styles = StyleSheet.create({
  header: { backgroundColor: colors.panel, borderBottomWidth: 1, borderBottomColor: colors.line },
  row: {
    minHeight: 56,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingHorizontal: 16,
  },
})
