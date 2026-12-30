import { ScrollView, StyleSheet, View } from 'react-native'
import { SafeAreaView } from 'react-native-safe-area-context'
import AppText from '../components/AppText'
import Button from '../components/Button'
import Card from '../components/Card'
import Chip from '../components/Chip'
import Logo from '../components/Logo'

const noop = () => {}

// 공통 부품을 모아 보는 임시 화면
// TODO(화면 이동, #278): 로그인(M-00)·내 출동(M-01) 경로를 만들면 지운다
export default function IndexScreen() {
  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.row}>
          <Logo />
          <AppText variant="title">내 출동</AppText>
        </View>
        <Card>
          <View style={styles.row}>
            <Chip label="출동 중" tone="red" />
            <Chip label="처리 완료" tone="green" />
            <Chip label="배회" tone="neutral" />
          </View>
          <AppText variant="place">금은방 정문</AppText>
          <AppText variant="sub" color="mute">
            금은방 · 12-29 23:43:37 발생
          </AppText>
          <AppText>출입문 앞 노란 선 옆에 한 사람이 앉아 있음</AppText>
        </Card>
        <Button label="처리 완료" onPress={noop} />
        <Button label="처리 완료" onPress={noop} disabled />
        <View style={styles.row}>
          <Button label="취소" kind="outline" size="medium" onPress={noop} style={styles.grow} />
          <Button label="처리 완료" size="medium" onPress={noop} style={styles.grow} />
        </View>
        <Button label="로그아웃" kind="outline" size="small" onPress={noop} style={styles.start} />
        <Logo size={44} tone="muted" />
      </ScrollView>
    </SafeAreaView>
  )
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  content: { gap: 12, padding: 16 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  grow: { flex: 1 },
  start: { alignSelf: 'flex-start' },
})
