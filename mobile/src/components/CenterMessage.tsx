import type { ReactNode } from 'react'
import { ActivityIndicator, StyleSheet, View } from 'react-native'
import { colors } from '../theme/colors'
import AppText from './AppText'

interface CenterMessageProps {
  message: string
  /** 문구 위에 놓는 그림 */
  icon?: ReactNode
  /** 문구 아래에 놓는 버튼 */
  action?: ReactNode
}

/** 보여 줄 내용이 없을 때 화면 가운데에 두는 안내 */
export default function CenterMessage({ message, icon, action }: CenterMessageProps) {
  return (
    <View style={styles.center}>
      {icon}
      <AppText variant="title" accessibilityLiveRegion="polite" style={styles.message}>
        {message}
      </AppText>
      {action}
    </View>
  )
}

/** 처음 불러오는 중. label은 화면 읽기 프로그램이 읽는다 */
export function CenterLoading({ label }: { label: string }) {
  return (
    <View style={styles.center}>
      <ActivityIndicator size="large" color={colors.mute} accessibilityLabel={label} />
    </View>
  )
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 14, paddingBottom: 120 },
  message: { textAlign: 'center' },
})
