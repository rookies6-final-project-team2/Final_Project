import { useState, type ReactNode } from 'react'
import { ActivityIndicator, RefreshControl, ScrollView, StyleSheet, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import type { useDispatches } from '../../hooks/useDispatches'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { colors } from '../../theme/colors'
import type { Dispatch } from '../../types/dispatch'
import AppText from '../AppText'
import Button from '../Button'
import Logo from '../Logo'
import Notice from '../Notice'

interface DispatchListProps {
  query: ReturnType<typeof useDispatches>
  emptyMessage: string
  /** 불러온 출동이 1건 이상일 때 그릴 내용 */
  children: (dispatches: Dispatch[]) => ReactNode
}

/** 두 탭이 함께 쓰는 목록 틀. 불러오는 중·조회 실패·출동 없음을 보여 주고, 아래로 당기면 다시 조회한다 */
export default function DispatchList({ query, emptyMessage, children }: DispatchListProps) {
  const { data: dispatches, error, isFetching, isFetchNextPageError, refetch } = query
  const insets = useSafeAreaInsets()
  // 저절로 다시 조회할 때는 돌아가는 표시를 띄우지 않는다
  const [isPulling, setIsPulling] = useState(false)

  const pull = async () => {
    setIsPulling(true)
    await refetch()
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
      {dispatches === undefined ? (
        error === null ? (
          <View style={styles.center}>
            <ActivityIndicator
              size="large"
              color={colors.mute}
              accessibilityLabel="출동 목록을 불러오는 중"
            />
          </View>
        ) : (
          <View style={styles.center}>
            <AppText variant="title" accessibilityLiveRegion="polite" style={styles.message}>
              {apiErrorMessage(error, '출동 목록을 불러오지 못했습니다.')}
            </AppText>
            <Button
              label="다시 시도"
              kind="outline"
              size="medium"
              disabled={isFetching}
              onPress={() => refetch()}
            />
          </View>
        )
      ) : (
        <>
          {/* 다시 조회하지 못해도 이미 불러온 내용은 그대로 둔다 */}
          {error !== null && !isFetchNextPageError && <Notice message={apiErrorMessage(error)} />}
          {dispatches.length > 0 ? (
            children(dispatches)
          ) : (
            <View style={styles.center}>
              <Logo size={44} tone="muted" />
              <AppText variant="title" style={styles.message}>
                {emptyMessage}
              </AppText>
            </View>
          )}
        </>
      )}
    </ScrollView>
  )
}

const styles = StyleSheet.create({
  content: { flexGrow: 1, gap: 12, padding: 16 },
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 14, paddingBottom: 120 },
  message: { textAlign: 'center' },
})
