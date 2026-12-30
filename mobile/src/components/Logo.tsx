import { View } from 'react-native'
import { colors } from '../theme/colors'

interface LogoProps {
  size?: number
  /** muted: 출동이 없을 때처럼 흐리게 보일 때 */
  tone?: 'red' | 'muted'
}

/** 동그라미 안에 점이 있는 표시. 꾸밈이라 화면 읽기 프로그램에서는 건너뛴다 */
export default function Logo({ size = 22, tone = 'red' }: LogoProps) {
  const color = tone === 'red' ? colors.red : colors.line2
  const dot = Math.round(size * 0.36)
  return (
    <View
      accessible={false}
      importantForAccessibility="no-hide-descendants"
      style={{
        width: size,
        height: size,
        alignItems: 'center',
        justifyContent: 'center',
        borderRadius: size / 2,
        borderWidth: 2,
        borderColor: color,
      }}
    >
      <View style={{ width: dot, height: dot, borderRadius: dot / 2, backgroundColor: color }} />
    </View>
  )
}
