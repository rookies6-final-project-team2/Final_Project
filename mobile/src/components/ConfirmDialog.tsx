import { Modal, StyleSheet, View } from 'react-native'
import { colors } from '../theme/colors'
import AppText from './AppText'
import Button from './Button'

interface ConfirmDialogProps {
  visible: boolean
  title: string
  description: string
  confirmLabel: string
  /** 처리하는 동안에는 두 버튼과 뒤로 가기를 막는다 */
  isPending: boolean
  onConfirm: () => void
  onCancel: () => void
}

/** 화면을 어둡게 덮고 한 번 더 묻는 팝업 */
export default function ConfirmDialog({
  visible,
  title,
  description,
  confirmLabel,
  isPending,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  return (
    <Modal
      visible={visible}
      transparent
      animationType="fade"
      statusBarTranslucent
      navigationBarTranslucent
      onRequestClose={() => {
        if (!isPending) onCancel()
      }}
    >
      <View style={styles.dim}>
        <View style={styles.dialog}>
          <AppText variant="title" accessibilityRole="header">
            {title}
          </AppText>
          <AppText variant="sub" color="mute">
            {description}
          </AppText>
          <View style={styles.buttons}>
            <Button
              label="취소"
              kind="outline"
              size="medium"
              disabled={isPending}
              onPress={onCancel}
              style={styles.button}
            />
            <Button
              label={confirmLabel}
              size="medium"
              disabled={isPending}
              onPress={onConfirm}
              style={styles.button}
            />
          </View>
        </View>
      </View>
    </Modal>
  )
}

const styles = StyleSheet.create({
  dim: { flex: 1, justifyContent: 'center', padding: 20, backgroundColor: colors.dim },
  dialog: {
    gap: 14,
    paddingHorizontal: 20,
    paddingVertical: 24,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: colors.line2,
    backgroundColor: colors.raised,
  },
  buttons: { flexDirection: 'row', gap: 8, paddingTop: 6 },
  button: { flex: 1 },
})
