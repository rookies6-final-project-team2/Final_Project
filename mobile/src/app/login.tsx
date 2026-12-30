import { useRef } from 'react'
import { Image, Keyboard, KeyboardAvoidingView, ScrollView, StyleSheet, View, type ScrollViewInstance } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import AppText from '../components/AppText'
import LoginForm from '../components/login/LoginForm'
import Logo from '../components/Logo'
import { colors } from '../theme/colors'

/** M-00 로그인 */
export default function LoginScreen() {
  const insets = useSafeAreaInsets()
  const scrollRef = useRef<ScrollViewInstance>(null)

  // 키보드가 올라오거나 높이가 바뀌면 [로그인]까지 보이게 아래로 내린다
  const keepSubmitVisible = () => {
    if (Keyboard.isVisible()) scrollRef.current?.scrollToEnd()
  }

  return (
    <KeyboardAvoidingView behavior="padding" style={styles.screen}>
      <ScrollView
        ref={scrollRef}
        onLayout={keepSubmitVisible}
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={{ paddingBottom: insets.bottom + 24 }}
      >
        <View style={styles.hero}>
          <Image
            source={require('../../assets/images/login-camera.webp')}
            accessible={false}
            style={styles.photo}
          />
          <View style={[StyleSheet.absoluteFill, styles.shade]} />
          <View style={[styles.brand, { top: insets.top + 16 }]}>
            <Logo />
            <AppText variant="action">VLM 영상 관제</AppText>
          </View>
        </View>
        <View style={styles.body}>
          <View>
            <AppText variant="display" accessibilityRole="header">
              로그인
            </AppText>
            <AppText variant="sub" color="mute">
              출동 요원 계정으로 로그인하십시오.
            </AppText>
          </View>
          <LoginForm />
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  )
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  hero: { height: 310, overflow: 'hidden' },
  // 카메라가 오른쪽 위에 오도록 사진을 화면보다 크게 두고 왼쪽을 자른다
  photo: { position: 'absolute', top: -20, left: -100, right: 0, width: undefined, height: 558 },
  // 사진 아래쪽이 화면 배경으로 자연스럽게 이어지게 덮는다
  shade: {
    backgroundImage: `linear-gradient(to bottom, ${colors.nightShade35}, ${colors.nightShade10} 45%, ${colors.night})`,
  },
  brand: { position: 'absolute', left: 24, flexDirection: 'row', alignItems: 'center', gap: 10 },
  // 입력 부분이 화면 가운데에 가깝도록 사진 아래쪽에 겹쳐 올린다
  body: { gap: 24, marginTop: -40, paddingHorizontal: 24, paddingTop: 4 },
})
