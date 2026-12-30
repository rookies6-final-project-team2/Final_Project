import { router } from 'expo-router'
import type { ReactNode } from 'react'
import { StyleSheet, View } from 'react-native'
import { eventTypeDisplay } from '../../lib/dispatchDisplay'
import { appearanceDisplay, NO_SNAPSHOT, situationDisplay } from '../../lib/eventDetailDisplay'
import { formatKst } from '../../lib/time'
import type { Dispatch } from '../../types/dispatch'
import type { EventDetail } from '../../types/event'
import AppText from '../AppText'
import Card from '../Card'
import Chip from '../Chip'
import EventRow from '../dispatch/EventRow'
import Snapshot, { SnapshotFrame } from './Snapshot'

interface EventDetailContentProps {
  event: EventDetail
  /** 내 출동 화면을 거치지 않고 열면 없을 수 있다 */
  dispatch: Dispatch | undefined
  /** 상세를 다시 조회한다. 준비 중인 사진의 새 주소를 받을 때 쓴다 */
  onRefetch: () => Promise<unknown>
}

/** 이벤트 1건의 내용 (화면설계서 M-02 2~7번) */
export default function EventDetailContent({ event, dispatch, onRefetch }: EventDetailContentProps) {
  const situation = situationDisplay(event)
  const appearance = appearanceDisplay(event)
  const siblings = dispatch?.events.filter(({ event_id }) => event_id !== event.event_id) ?? []

  return (
    <>
      <View style={styles.heading}>
        <View style={styles.title}>
          <View>
            <Chip {...eventTypeDisplay(event.type)} />
          </View>
          <AppText variant="place" accessibilityRole="header" style={styles.camera}>
            {event.camera_name}
          </AppText>
        </View>
        <AppText variant="sub" color="mute">
          {dispatch && `${dispatch.site} · `}
          {formatKst(event.started_at)} 발생
        </AppText>
      </View>
      {event.snapshot ? (
        <Snapshot snapshot={event.snapshot} onRefetch={onRefetch} />
      ) : (
        <SnapshotFrame message={NO_SNAPSHOT} />
      )}
      <Section title="상황 설명">
        <AppText
          variant={situation.description === null ? 'body' : 'bodyBold'}
          color={situation.isEmpty ? 'mute' : 'ivory'}
        >
          {situation.summary}
        </AppText>
        {situation.description !== null && <AppText>{situation.description}</AppText>}
      </Section>
      <Section title="인상착의">
        <AppText color={appearance.isEmpty ? 'mute' : 'ivory'}>{appearance.text}</AppText>
      </Section>
      {siblings.map((sibling) => (
        <EventRow
          key={sibling.event_id}
          event={sibling}
          title="같은 출동"
          // 뒤로 가면 앞서 본 이벤트가 아니라 내 출동으로 간다 (화면설계서 2.1)
          onPress={() =>
            router.replace({
              pathname: '/events/[eventId]',
              params: { eventId: sibling.event_id },
            })
          }
        />
      ))}
    </>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card>
      <AppText variant="labelBold" color="mute" accessibilityRole="header">
        {title}
      </AppText>
      {children}
    </Card>
  )
}

const styles = StyleSheet.create({
  heading: { gap: 2 },
  title: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  camera: { flexShrink: 1 },
})
