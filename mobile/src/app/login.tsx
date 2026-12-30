import { StyleSheet, View } from 'react-native'
import { SafeAreaView } from 'react-native-safe-area-context'
import AppText from '../components/AppText'
import Button from '../components/Button'
import Logo from '../components/Logo'
import { useSession } from '../session/SessionContext'

/** M-00 로그인 */
export default function LoginScreen() {
  const { logIn } = useSession()
  return (
    <SafeAreaView style={styles.screen}>
      <Logo size={32} />
      <View>
        <AppText variant="display" accessibilityRole="header">
          로그인
        </AppText>
        <AppText variant="sub" color="mute">
          출동 요원 계정으로 로그인하십시오.
        </AppText>
      </View>
      {/* TODO(로그인, #278): 아이디·비밀번호 입력과 오류 문구. 지금은 누르면 바로 들어간다 */}
      <Button label="로그인" onPress={logIn} />
    </SafeAreaView>
  )
}

const styles = StyleSheet.create({
  screen: { flex: 1, justifyContent: 'center', gap: 24, paddingHorizontal: 24 },
})
