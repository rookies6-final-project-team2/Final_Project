import { QueryClientProvider } from '@tanstack/react-query'
import { Stack } from 'expo-router'
import { StatusBar } from 'expo-status-bar'
import { queryClient } from '../api/queryClient'
import { SessionProvider, useSession } from '../session/SessionContext'
import { colors } from '../theme/colors'

export default function RootLayout() {
  return (
    <QueryClientProvider client={queryClient}>
      <SessionProvider>
        <StatusBar style="light" />
        <RootStack />
      </SessionProvider>
    </QueryClientProvider>
  )
}

// 로그인 여부가 바뀌면 열 수 있는 화면도 바뀐다.
// 로그인하면 M-01로, 로그아웃하면 M-00으로 옮겨지고 뒤로 가기로 되돌아가지 않는다 (화면설계서 2.1)
function RootStack() {
  const { user } = useSession()
  const isLoggedIn = user !== null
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
