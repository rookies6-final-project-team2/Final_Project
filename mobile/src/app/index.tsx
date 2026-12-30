import { useState } from 'react'
import { ScrollView, StyleSheet, View } from 'react-native'
import AppText from '../components/AppText'
import Button from '../components/Button'
import ConfirmDialog from '../components/ConfirmDialog'
import ActiveDispatches from '../components/dispatch/ActiveDispatches'
import Header from '../components/Header'
import Logo from '../components/Logo'
import Notice from '../components/Notice'
import TabBar from '../components/TabBar'
import { useDispatches } from '../hooks/useDispatches'
import { useLogout } from '../hooks/useLogout'
import { useSession } from '../session/SessionContext'

type TabKey = 'active' | 'completed'

/** M-01 내 출동. 상세에 다녀와도 보던 탭이 그대로 남는다 */
export default function DispatchListScreen() {
  const { user } = useSession()
  const { mutate: logOut, isPending: isLoggingOut, isError: hasLogoutFailed } = useLogout()
  const active = useDispatches('SENT')
  const [tab, setTab] = useState<TabKey>('active')
  const [isConfirming, setIsConfirming] = useState(false)

  const activeCount = active.data?.length ?? 0
  const tabs = [
    { key: 'active', label: '진행 중', count: activeCount },
    { key: 'completed', label: '처리 완료' },
  ] as const

  return (
    <View style={styles.screen}>
      <Header below={<TabBar tabs={tabs} selected={tab} onSelect={setTab} />}>
        <Logo />
        <AppText variant="title" accessibilityRole="header" style={styles.title}>
          내 출동
        </AppText>
        <AppText variant="labelBold" numberOfLines={1} style={styles.name}>
          {user?.name}
        </AppText>
        <Button
          label="로그아웃"
          kind="outline"
          size="small"
          disabled={isLoggingOut}
          onPress={() => (activeCount > 0 ? setIsConfirming(true) : logOut())}
        />
      </Header>
      {hasLogoutFailed && (
        <View style={styles.notice}>
          <Notice message="로그아웃하지 못했습니다. 다시 시도하십시오." />
        </View>
      )}
      {tab === 'active' ? (
        <ActiveDispatches query={active} />
      ) : (
        <ScrollView contentContainerStyle={styles.content}>
          {/* TODO(처리 완료 목록, #286): 날짜별 카드와 [더 보기] (화면설계서 M-01 8~10번) */}
          <AppText color="mute">처리 완료한 출동이 표시될 자리</AppText>
        </ScrollView>
      )}
      <ConfirmDialog
        visible={isConfirming}
        title="로그아웃하시겠습니까?"
        description={`진행 중인 출동이 ${activeCount}건 있습니다.`}
        confirmLabel="로그아웃"
        isPending={isLoggingOut}
        onCancel={() => setIsConfirming(false)}
        onConfirm={() => logOut(undefined, { onError: () => setIsConfirming(false) })}
      />
    </View>
  )
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  title: { marginRight: 'auto' },
  name: { flexShrink: 1 },
  notice: { paddingHorizontal: 16, paddingTop: 16 },
  content: { padding: 16 },
})
