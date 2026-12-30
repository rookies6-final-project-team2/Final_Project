import { StyleSheet, View } from 'react-native'
import { formatKst } from '../../lib/time'
import { colors } from '../../theme/colors'
import type { EventDetail } from '../../types/event'
import AppText from '../AppText'
import BottomBar from '../BottomBar'
import Button from '../Button'

interface CompleteFooterProps {
  dispatch: EventDetail['dispatch']
  onPress: () => void
}

/** 상세 화면 아래에 고정한 [처리 완료]. 끝난 출동이면 완료 시각을 보여 준다 (화면설계서 M-02 8·12번) */
export default function CompleteFooter({ dispatch, onPress }: CompleteFooterProps) {
  const { status, completed_at } = dispatch
  return (
    <BottomBar>
      {status === 'COMPLETED' ? (
        <View style={styles.completed}>
          <AppText variant="action" color="green">
            {completed_at !== null && `${formatKst(completed_at)} `}처리 완료
          </AppText>
        </View>
      ) : (
        <Button label="처리 완료" onPress={onPress} />
      )}
    </BottomBar>
  )
}

const styles = StyleSheet.create({
  completed: {
    minHeight: 52,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 10,
    borderWidth: 1,
    borderColor: colors.greenTintLine,
    backgroundColor: colors.greenTint,
  },
})
