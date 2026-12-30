// Expo Router가 함께 설치하지만 이 앱은 쓰지 않는 네이티브 라이브러리를 안드로이드 빌드에서 뺀다
// C++ 코드가 많아 빌드 시간과 메모리를 많이 쓴다
// 애니메이션·제스처·Drawer를 쓰게 되면 해당 줄을 지우고 다시 빌드한다
const excluded = { platforms: { android: null } }

module.exports = {
  dependencies: {
    'react-native-gesture-handler': excluded,
    'react-native-reanimated': excluded,
    'react-native-worklets': excluded,
  },
}
