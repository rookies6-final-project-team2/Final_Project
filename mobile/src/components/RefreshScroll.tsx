import { useState, type ReactNode } from 'react'
import { RefreshControl, ScrollView, StyleSheet } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { colors } from '../theme/colors'

interface RefreshScrollProps {
  onRefresh: () => Promise<unknown>
  children: ReactNode
}

/** 세로로 스크롤하고, 아래로 당기면 다시 조회하는 화면 본문 */
export default function RefreshScroll({ onRefresh, children }: RefreshScrollProps) {
  const insets = useSafeAreaInsets()
  // 저절로 다시 조회할 때는 돌아가는 표시를 띄우지 않는다
  const [isPulling, setIsPulling] = useState(false)

  const pull = async () => {
    setIsPulling(true)
    await onRefresh()
    setIsPulling(false)
  }

  return (
    <ScrollView
      contentContainerStyle={[styles.content, { paddingBottom: insets.bottom + 16 }]}
      refreshControl={
        <RefreshControl
          refreshing={isPulling}
          onRefresh={pull}
          colors={[colors.ivory]}
          progressBackgroundColor={colors.raised}
        />
      }
    >
      {children}
    </ScrollView>
  )
}

const styles = StyleSheet.create({
  content: { flexGrow: 1, gap: 12, padding: 16 },
})
