import { StyleSheet, View } from 'react-native'
import { colors } from '../theme/colors'
import AppText from './AppText'

export type ChipTone = 'red' | 'green' | 'neutral'

interface ChipProps {
  label: string
  /** red: 침입·출동 중, green: 처리 완료, neutral: 그 밖의 이벤트 종류와 모르는 값 */
  tone: ChipTone
}

/** 이벤트 종류·출동 상태 칩 */
export default function Chip({ label, tone }: ChipProps) {
  return (
    <View style={[styles.base, styles[tone]]}>
      <AppText variant="chip" color={textColor[tone]}>
        {label}
      </AppText>
    </View>
  )
}

const textColor = { red: 'typeAlert', green: 'green', neutral: 'mute' } as const

const styles = StyleSheet.create({
  base: {
    alignSelf: 'flex-start',
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 9,
    paddingVertical: 2,
  },
  red: { backgroundColor: colors.redTint, borderColor: colors.redTintLine },
  green: { backgroundColor: colors.greenTint, borderColor: colors.greenTintLine },
  neutral: { backgroundColor: colors.raised, borderColor: colors.line2 },
})
