import { Stack } from 'expo-router'
import { StatusBar } from 'expo-status-bar'
import { SessionProvider, useSession } from '../session/SessionContext'
import { colors } from '../theme/colors'

export default function RootLayout() {
  return (
    <SessionProvider>
      <StatusBar style="light" />
      <RootStack />
    </SessionProvider>
  )
}

// 로그인 여부가 바뀌면 열 수 있는 화면도 바뀐다.
// 로그인하면 M-01로, 로그아웃하면 M-00으로 옮겨지고 뒤로 가기로 되돌아가지 않는다 (화면설계서 2.1)
function RootStack() {
  const { isLoggedIn } = useSession()
  return (
    <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.night } }}>
      <Stack.Protected guard={isLoggedIn}>
        <Stack.Screen name="index" />
        <Stack.Screen name="events/[eventId]" />
      </Stack.Protected>
      <Stack.Protected guard={!isLoggedIn}>
        <Stack.Screen name="login" />
      </Stack.Protected>
    </Stack>
  )
}
