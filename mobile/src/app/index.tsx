import { router } from 'expo-router'
import { useState } from 'react'
import { ScrollView, StyleSheet, View } from 'react-native'
import AppText from '../components/AppText'
import Button from '../components/Button'
import Header from '../components/Header'
import Logo from '../components/Logo'
import TabBar from '../components/TabBar'
import { useLogout } from '../hooks/useLogout'
import { useSession } from '../session/SessionContext'

const TABS = [
  { key: 'active', label: '진행 중' },
  { key: 'completed', label: '처리 완료' },
] as const

type TabKey = (typeof TABS)[number]['key']

/** M-01 내 출동. 상세에 다녀와도 보던 탭이 그대로 남는다 */
export default function DispatchListScreen() {
  const { user } = useSession()
  const { mutate: logOut, isPending: isLoggingOut } = useLogout()
  const [tab, setTab] = useState<TabKey>('active')

  return (
    <View style={styles.screen}>
      <Header below={<TabBar tabs={TABS} selected={tab} onSelect={setTab} />}>
        <Logo />
        <AppText variant="title" accessibilityRole="header" style={styles.title}>
          내 출동
        </AppText>
        {/* TODO(출동 목록, #286): 진행 중인 출동이 있을 때 로그아웃 확인, 로그아웃 실패 안내 */}
        <AppText variant="labelBold">{user?.name}</AppText>
        <Button
          label="로그아웃"
          kind="outline"
          size="small"
          disabled={isLoggingOut}
          onPress={() => logOut()}
        />
      </Header>
      <ScrollView key={tab} contentContainerStyle={styles.content}>
        {/* TODO(출동 목록, #286): D-03 출동 카드로 바꾼다. 아래는 화면 이동을 확인하는 임시 내용 */}
        <AppText color="mute">
          {tab === 'active' ? '진행 중인 출동이 표시될 자리' : '처리 완료한 출동이 표시될 자리'}
        </AppText>
        <Button
          label="출동 상세 열기"
          kind="outline"
          size="medium"
          onPress={() =>
            router.push({ pathname: '/events/[eventId]', params: { eventId: 'sample' } })
          }
        />
      </ScrollView>
    </View>
  )
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  title: { flex: 1 },
  content: { gap: 12, padding: 16 },
})
