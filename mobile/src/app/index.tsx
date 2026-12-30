import { useState } from 'react'
import { StyleSheet, View } from 'react-native'
import AppText from '../components/AppText'
import Button from '../components/Button'
import ConfirmDialog from '../components/ConfirmDialog'
import ActiveDispatches from '../components/dispatch/ActiveDispatches'
import CompletedDispatches from '../components/dispatch/CompletedDispatches'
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

  // 목록을 불러오지 못해 건수를 모르면 0으로 보고 확인 없이 로그아웃한다. 출동은 서버에 그대로 남는다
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
          size="compact"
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
        <CompletedDispatches />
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
})
