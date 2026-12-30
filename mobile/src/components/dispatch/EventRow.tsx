import { Pressable, StyleSheet, View } from 'react-native'
import { eventTypeDisplay } from '../../lib/dispatchDisplay'
import { formatKstTime } from '../../lib/time'
import { colors } from '../../theme/colors'
import type { DispatchEvent } from '../../types/dispatch'
import AppText from '../AppText'
import Chip from '../Chip'

interface EventRowProps {
  event: DispatchEvent
  onPress: () => void
}

/** 출동에 묶인 이벤트 한 줄. 누르면 상세로 간다 */
export default function EventRow({ event, onPress }: EventRowProps) {
  const { label, tone } = eventTypeDisplay(event.type)
  const occurredAt = `${formatKstTime(event.started_at)} 발생`
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${label}, ${occurredAt}, 상세`}
      onPress={onPress}
      style={({ pressed }) => [styles.row, pressed && styles.pressed]}
    >
      <View>
        <Chip label={label} tone={tone} />
      </View>
      <AppText variant="time" style={styles.time}>
        {occurredAt}
      </AppText>
      <AppText variant="label" color="mute">
        상세
      </AppText>
      <View style={styles.chevron} />
    </Pressable>
  )
}

const styles = StyleSheet.create({
  row: {
    minHeight: 52,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingHorizontal: 12,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: colors.line2,
    backgroundColor: colors.raised,
  },
  pressed: { backgroundColor: colors.line },
  time: { flex: 1 },
  // 오른쪽 꺾쇠. 정사각형의 두 변만 그려 45도 돌린다
  chevron: {
    width: 9,
    height: 9,
    marginRight: 4,
    borderTopWidth: 2,
    borderRightWidth: 2,
    borderColor: colors.mute,
    transform: [{ rotate: '45deg' }],
  },
})
