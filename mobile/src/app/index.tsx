import { StyleSheet, Text, View } from 'react-native'

// TODO(화면 이동, #278): 로그인(M-00)·내 출동(M-01) 경로를 만들면 이 화면을 바꾼다
export default function IndexScreen() {
  return (
    <View style={styles.screen}>
      <Text style={styles.title}>AIVIS</Text>
    </View>
  )
}

const styles = StyleSheet.create({
  screen: { flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: '#0b1120' },
  title: { color: '#e9edf5', fontSize: 24, fontWeight: '700' },
})
