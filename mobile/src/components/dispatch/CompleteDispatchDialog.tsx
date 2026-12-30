import { StyleSheet, View } from 'react-native'
import { ApiError } from '../../api/client'
import { useCompleteDispatch } from '../../hooks/useCompleteDispatch'
import { eventTypeDisplay } from '../../lib/dispatchDisplay'
import { colors } from '../../theme/colors'
import type { EventType } from '../../types/dispatch'
import AppText from '../AppText'
import Chip from '../Chip'
import ConfirmDialog from '../ConfirmDialog'

export interface CompleteTarget {
  dispatchId: string
  /** 칩으로 보여 줄 이벤트 종류. 묶인 이벤트가 없으면 undefined */
  type: EventType | undefined
  cameraName: string
  eventCount: number
}

interface CompleteDispatchDialogProps {
  /** 처리 완료할 출동. null이면 팝업을 닫는다 */
  target: CompleteTarget | null
  onClose: () => void
  /** 처리 완료하고 목록을 다시 조회한 뒤 */
  onCompleted?: () => void
}

/**
 * 처리 완료 확인 팝업 (화면설계서 3.5, M-02 9~11번)
 * 처리 완료하면 출동 카드가 목록에서 사라지므로 카드 안이 아니라 화면에 둔다
 */
export default function CompleteDispatchDialog({
  target,
  onClose,
  onCompleted,
}: CompleteDispatchDialogProps) {
  const { mutate, isPending, error, reset } = useCompleteDispatch()
  if (target === null) return null

  const { dispatchId, type, cameraName, eventCount } = target
  // 4xx는 내 출동이 아니거나 상태가 바뀐 것이라 다시 시도해도 처리할 수 없다
  const isUnavailable = error instanceof ApiError && error.status < 500

  const close = () => {
    reset()
    onClose()
  }
  const complete = () =>
    mutate(dispatchId, {
      onSuccess: () => {
        close()
        onCompleted?.()
      },
    })

  return (
    <ConfirmDialog
      visible
      title="출동을 처리 완료하시겠습니까?"
      description={`이 출동의 이벤트 ${eventCount}건이 함께 처리 완료됩니다. 완료한 뒤에는 되돌릴 수 없습니다.`}
      errorMessage={error && errorMessage(isUnavailable)}
      cancelLabel={isUnavailable ? '닫기' : '취소'}
      confirmLabel={error ? '다시 시도' : '처리 완료'}
      isPending={isPending}
      onCancel={close}
      onConfirm={isUnavailable ? undefined : complete}
    >
      <View style={styles.target}>
        {type && (
          <View>
            <Chip {...eventTypeDisplay(type)} />
          </View>
        )}
        <AppText variant="subBold" style={styles.name}>
          {cameraName} · {eventCount}건
        </AppText>
      </View>
    </ConfirmDialog>
  )
}

function errorMessage(isUnavailable: boolean): string {
  return isUnavailable
    ? '이 출동을 처리할 수 없습니다.'
    : '처리하지 못했습니다. 다시 시도하십시오.'
}

const styles = StyleSheet.create({
  target: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingHorizontal: 14,
    paddingVertical: 12,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: colors.line2,
    backgroundColor: colors.night,
  },
  name: { flexShrink: 1 },
})
