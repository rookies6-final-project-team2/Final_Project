import { useRef, useState } from 'react'
import { StyleSheet, View, type TextInputInstance } from 'react-native'
import { loginFailure, useLogin, type LoginFailure } from '../../hooks/useLogin'
import AppText from '../AppText'
import Button from '../Button'
import TextField from '../TextField'

// 화면설계서 M-00 3·4번
const FAILURE_MESSAGES: Record<LoginFailure, string> = {
  credentials: '아이디 또는 비밀번호가 올바르지 않습니다.',
  role: '출동 요원 계정만 사용할 수 있습니다.',
  failed: '일시적인 오류가 발생했습니다. 다시 시도하십시오.',
}

/** M-00 로그인 입력 */
export default function LoginForm() {
  const [loginId, setLoginId] = useState('')
  const [password, setPassword] = useState('')
  const passwordRef = useRef<TextInputInstance>(null)
  const { mutate, error, isPending, reset } = useLogin()

  const failure = loginFailure(error)
  const canSubmit = loginId !== '' && password !== '' && !isPending

  const submit = () => {
    if (!canSubmit) return
    mutate(
      { login_id: loginId, password },
      {
        onError: (e) => {
          // 아이디·비밀번호가 다르면 비밀번호만 비우고 바로 다시 입력하게 한다
          if (loginFailure(e) !== 'credentials') return
          setPassword('')
          passwordRef.current?.focus()
        },
      },
    )
  }

  /** 다시 입력하기 시작하면 이전 실패 안내를 지운다 */
  const clearFailure = () => {
    if (failure !== null) reset()
  }

  return (
    <View style={styles.form}>
      <TextField
        label="아이디"
        placeholder="아이디 입력"
        value={loginId}
        onChangeText={(value) => {
          setLoginId(value)
          clearFailure()
        }}
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="username"
        returnKeyType="next"
        submitBehavior="submit"
        onSubmitEditing={() => passwordRef.current?.focus()}
      />
      <TextField
        ref={passwordRef}
        label="비밀번호"
        placeholder="비밀번호 입력"
        value={password}
        onChangeText={(value) => {
          setPassword(value)
          // 실패한 뒤 칸을 비울 때도 불리므로, 새로 입력했을 때만 안내를 지운다
          if (value !== '') clearFailure()
        }}
        invalid={failure === 'credentials'}
        secureTextEntry
        autoCapitalize="none"
        autoCorrect={false}
        autoComplete="current-password"
        returnKeyType="go"
        submitBehavior="submit"
        onSubmitEditing={submit}
      />
      {failure !== null && (
        <AppText variant="label" color="typeAlert" accessibilityLiveRegion="assertive">
          {FAILURE_MESSAGES[failure]}
        </AppText>
      )}
      <Button
        label={isPending ? '로그인 중…' : '로그인'}
        onPress={submit}
        disabled={!canSubmit}
        style={styles.submit}
      />
    </View>
  )
}

const styles = StyleSheet.create({
  form: { gap: 8 },
  submit: { marginTop: 16 },
})
