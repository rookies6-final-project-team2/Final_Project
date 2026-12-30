import { router } from 'expo-router'
import { StyleSheet, View } from 'react-native'
import { dispatchStatusDisplay, NO_SUMMARY } from '../../lib/dispatchDisplay'
import { formatKst } from '../../lib/time'
import type { Dispatch } from '../../types/dispatch'
import AppText from '../AppText'
import Button from '../Button'
import Card from '../Card'
import Chip from '../Chip'
import EventRow from './EventRow'

interface ActiveDispatchCardProps {
  dispatch: Dispatch
  onComplete: () => void
}

/** 진행 중인 출동 1건 (화면설계서 M-01 4~6번) */
export default function ActiveDispatchCard({ dispatch, onComplete }: ActiveDispatchCardProps) {
  return (
    <Card style={styles.card}>
      <View style={styles.top}>
        <Chip {...dispatchStatusDisplay(dispatch.status)} />
        <AppText variant="label" color="mute">
          {formatKst(dispatch.sent_at)} 발송
        </AppText>
      </View>
      <View style={styles.place}>
        <AppText variant="place">{dispatch.camera_name}</AppText>
        <AppText variant="sub" color="mute">
          {dispatch.site}
        </AppText>
      </View>
      <AppText color={dispatch.summary === null ? 'mute' : 'ivory'}>
        {dispatch.summary ?? NO_SUMMARY}
      </AppText>
      <View style={styles.events}>
        {dispatch.events.map((event) => (
          <EventRow
            key={event.event_id}
            event={event}
            onPress={() =>
              router.push({
                pathname: '/events/[eventId]',
                params: { eventId: event.event_id },
              })
            }
          />
        ))}
      </View>
      <Button label="처리 완료" onPress={onComplete} />
    </Card>
  )
}

const styles = StyleSheet.create({
  card: { gap: 14, padding: 16, borderRadius: 14 },
  top: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  place: { gap: 2 },
  events: { gap: 8 },
})
