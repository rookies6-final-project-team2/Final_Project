import { router, useLocalSearchParams } from 'expo-router'
import { ScrollView, StyleSheet, View } from 'react-native'
import AppText from '../../components/AppText'
import BackButton from '../../components/BackButton'
import Header from '../../components/Header'

/** M-02 출동 상세. 이벤트 1건을 보여 준다 */
export default function DispatchDetailScreen() {
  const { eventId } = useLocalSearchParams<{ eventId: string }>()

  // 푸시나 링크로 바로 열려 돌아갈 화면이 없으면 내 출동으로 간다
  const goBack = () => (router.canGoBack() ? router.back() : router.replace('/'))

  return (
    <View style={styles.screen}>
      <Header>
        <BackButton onPress={goBack} />
        <AppText variant="title" accessibilityRole="header">
          출동 상세
        </AppText>
      </Header>
      <ScrollView contentContainerStyle={styles.content}>
        {/* TODO(출동 상세, #278): 근거 스냅샷, 상황 설명, 인상착의, 처리 완료 */}
        <AppText color="mute">이벤트 {eventId}의 내용이 표시될 자리</AppText>
      </ScrollView>
    </View>
  )
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  content: { gap: 12, padding: 16 },
})
