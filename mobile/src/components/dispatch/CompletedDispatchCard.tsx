import { router } from 'expo-router'
import { Pressable, StyleSheet, View } from 'react-native'
import { dispatchStatusDisplay, eventTypeDisplay, NO_SUMMARY } from '../../lib/dispatchDisplay'
import { formatKstTime } from '../../lib/time'
import type { Dispatch } from '../../types/dispatch'
import AppText from '../AppText'
import Card from '../Card'
import Chip from '../Chip'

/** 처리 완료한 출동 1건. 누르면 첫 이벤트의 상세로 간다 (화면설계서 M-01 9번) */
export default function CompletedDispatchCard({ dispatch }: { dispatch: Dispatch }) {
  const { status, camera_name, summary, sent_at, completed_at, events } = dispatch
  const first = events[0]
  const type = first && eventTypeDisplay(first.type)

  return (
    <Pressable
      accessibilityRole="button"
      disabled={first === undefined}
      onPress={() => {
        if (first) {
          router.push({ pathname: '/events/[eventId]', params: { eventId: first.event_id } })
        }
      }}
      style={({ pressed }) => pressed && styles.pressed}
    >
      <Card>
        <View style={styles.top}>
          <Chip {...dispatchStatusDisplay(status)} />
          <AppText variant="caption" color="mute">
            {formatKstTime(sent_at)} 발송
            {completed_at !== null && ` · ${formatKstTime(completed_at)} 완료`}
          </AppText>
        </View>
        <View style={styles.title}>
          <AppText variant="action">{camera_name}</AppText>
          {type && (
            <AppText variant="subBold" color={type.tone === 'red' ? 'typeAlert' : 'ivory'}>
              {type.label}
              {events.length > 1 && ` 외 ${events.length - 1}건`}
            </AppText>
          )}
        </View>
        <AppText variant="sub" color="mute">
          {summary ?? NO_SUMMARY}
        </AppText>
      </Card>
    </Pressable>
  )
}

const styles = StyleSheet.create({
  pressed: { opacity: 0.7 },
  top: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 6,
  },
  title: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', columnGap: 8 },
})
