const { withGradleProperties } = require('expo/config-plugins')

const KEY = 'expo.android.cmakeObjectPathMax'

/**
 * Windows에서 C++ 파일 경로가 260자를 넘어 빌드가 실패하는 것을 막는다
 * Expo는 CMake가 긴 파일 이름을 줄이지 않게 하는데(기본 1024자), 기본 CMake 3.22.1의 Ninja는 긴 경로를 지원하지 않는다
 * 0이면 CMake 기본값(Windows 250자)을 써서 긴 이름을 자동으로 줄인다
 */
module.exports = function withShortObjectPaths(config) {
  return withGradleProperties(config, (mod) => {
    mod.modResults = mod.modResults.filter((item) => item.key !== KEY)
    mod.modResults.push({ type: 'property', key: KEY, value: '0' })
    return mod
  })
}
