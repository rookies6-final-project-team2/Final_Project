import { router, useLocalSearchParams } from 'expo-router'
import { useState } from 'react'
import { StyleSheet, View } from 'react-native'
import { ApiError } from '../../api/client'
import AppText from '../../components/AppText'
import BackButton from '../../components/BackButton'
import Button from '../../components/Button'
import CenterMessage, { CenterLoading } from '../../components/CenterMessage'
import Chip from '../../components/Chip'
import CompleteFooter from '../../components/detail/CompleteFooter'
import EventDetailContent from '../../components/detail/EventDetailContent'
import CompleteDispatchDialog from '../../components/dispatch/CompleteDispatchDialog'
import Header from '../../components/Header'
import Notice from '../../components/Notice'
import RefreshScroll from '../../components/RefreshScroll'
import { useLoadedDispatch } from '../../hooks/useDispatches'
import { useEventDetail } from '../../hooks/useEventDetail'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import { dispatchStatusDisplay } from '../../lib/dispatchDisplay'

/** M-02 출동 상세. 이벤트 1건을 보여 준다 */
export default function DispatchDetailScreen() {
  const { eventId } = useLocalSearchParams<{ eventId: string }>()
  const { data: event, error, isFetching, refetch } = useEventDetail(eventId)
  const dispatch = useLoadedDispatch(eventId)
  const [pullCount, setPullCount] = useState(0)
  const [isCompleting, setIsCompleting] = useState(false)
  // 4xx는 내 출동이 아니거나 없는 이벤트라 다시 시도해도 볼 수 없다
  const isUnavailable = error instanceof ApiError && error.status < 500

  // 당겨서 새로 고치면 불러오지 못한 사진도 처음부터 다시 시도한다
  const pull = async () => {
    await refetch()
    setPullCount((count) => count + 1)
  }

  // 푸시나 링크로 바로 열려 돌아갈 화면이 없으면 내 출동으로 간다
  const goBack = () => (router.canGoBack() ? router.back() : router.replace('/'))

  return (
    <View style={styles.screen}>
      <Header>
        <BackButton onPress={goBack} />
        <AppText variant="title" accessibilityRole="header" style={styles.title}>
          출동 상세
        </AppText>
        {event && !isUnavailable && (
          <View>
            <Chip {...dispatchStatusDisplay(event.dispatch.status)} />
          </View>
        )}
      </Header>
      {/* 같은 출동의 다른 이벤트로 바뀌면 맨 위부터 보여 준다 */}
      <RefreshScroll key={eventId} onRefresh={pull}>
        {isUnavailable ? (
          <CenterMessage
            message="이 이벤트를 볼 수 없습니다."
            action={<Button label="내 출동" kind="outline" size="medium" onPress={goBack} />}
          />
        ) : event ? (
          <>
            {/* 다시 조회하지 못해도 이미 불러온 내용은 그대로 둔다 */}
            {error !== null && <Notice message={apiErrorMessage(error)} />}
            <EventDetailContent
              key={pullCount}
              event={event}
              dispatch={dispatch}
              onRefetch={refetch}
            />
          </>
        ) : error === null ? (
          <CenterLoading label="출동 상세를 불러오는 중" />
        ) : (
          <CenterMessage
            message={apiErrorMessage(error)}
            action={
              <Button
                label="다시 시도"
                kind="outline"
                size="medium"
                disabled={isFetching}
                onPress={() => refetch()}
              />
            }
          />
        )}
      </RefreshScroll>
      {event && !isUnavailable && (
        <CompleteFooter dispatch={event.dispatch} onPress={() => setIsCompleting(true)} />
      )}
      <CompleteDispatchDialog
        target={
          event && isCompleting
            ? {
                dispatchId: event.dispatch.dispatch_id,
                type: event.type,
                cameraName: event.camera_name,
                eventCount: event.dispatch.event_ids.length,
              }
            : null
        }
        onClose={() => setIsCompleting(false)}
        onCompleted={goBack}
      />
    </View>
  )
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  title: { marginRight: 'auto' },
})
