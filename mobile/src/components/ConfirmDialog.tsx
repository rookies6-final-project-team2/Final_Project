import type { ReactNode } from 'react'
import { Modal, StyleSheet, View } from 'react-native'
import { colors } from '../theme/colors'
import AppText from './AppText'
import Button from './Button'

interface ConfirmDialogProps {
  visible: boolean
  title: string
  description: string
  /** 제목과 설명 사이에 넣는 내용 */
  children?: ReactNode
  /** 처리하지 못했을 때 팝업 안에 보여 주는 문구 */
  errorMessage?: string | null
  confirmLabel: string
  cancelLabel?: string
  /** 처리하는 동안에는 두 버튼과 뒤로 가기를 막는다 */
  isPending: boolean
  /** 없으면 취소 버튼만 보여 준다 */
  onConfirm?: () => void
  onCancel: () => void
}

/** 화면을 어둡게 덮고 한 번 더 묻는 팝업 */
export default function ConfirmDialog({
  visible,
  title,
  description,
  children,
  errorMessage,
  confirmLabel,
  cancelLabel = '취소',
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
          {children}
          <AppText variant="sub" color="mute">
            {description}
          </AppText>
          {errorMessage && (
            <AppText variant="sub" color="typeAlert" accessibilityLiveRegion="polite">
              {errorMessage}
            </AppText>
          )}
          <View style={styles.buttons}>
            <Button
              label={cancelLabel}
              kind="outline"
              size="medium"
              disabled={isPending}
              onPress={onCancel}
              style={styles.button}
            />
            {onConfirm && (
              <Button
                label={confirmLabel}
                size="medium"
                disabled={isPending}
                onPress={onConfirm}
                style={styles.button}
              />
            )}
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
