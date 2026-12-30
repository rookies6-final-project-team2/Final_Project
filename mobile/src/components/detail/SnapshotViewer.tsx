import { Image, Modal, Pressable, StyleSheet, useWindowDimensions, View } from 'react-native'
import { useSafeAreaInsets } from 'react-native-safe-area-context'
import { colors } from '../../theme/colors'
import type { EventSnapshot } from '../../types/event'
import Button from '../Button'
import TargetBox from './TargetBox'

interface SnapshotViewerProps {
  visible: boolean
  snapshot: EventSnapshot
  /** 사진의 가로 ÷ 세로 */
  ratio: number
  onClose: () => void
}

/** 근거 스냅샷 크게 보기. 가로로 긴 사진이라 옆으로 돌려 화면을 채운다 */
export default function SnapshotViewer({ visible, snapshot, ratio, onClose }: SnapshotViewerProps) {
  const screen = useWindowDimensions()
  const insets = useSafeAreaInsets()
  // 돌린 뒤에는 화면의 세로가 사진의 가로가 된다. 잘리지 않는 가장 큰 크기로 맞춘다
  const width = Math.min(screen.height, screen.width * ratio)

  return (
    <Modal
      visible={visible}
      animationType="fade"
      statusBarTranslucent
      navigationBarTranslucent
      onRequestClose={onClose}
    >
      <Pressable accessible={false} onPress={onClose} style={styles.screen}>
        <View style={{ width, aspectRatio: ratio, transform: [{ rotate: '90deg' }] }}>
          <Image
            source={{ uri: snapshot.url }}
            accessibilityLabel="근거 스냅샷"
            style={StyleSheet.absoluteFill}
          />
          <TargetBox bbox={snapshot.bbox} />
        </View>
      </Pressable>
      <View style={[styles.close, { bottom: insets.bottom + 12 }]}>
        <Button label="닫기" kind="outline" size="medium" onPress={onClose} style={styles.button} />
      </View>
    </Modal>
  )
}

const styles = StyleSheet.create({
  screen: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colors.night,
  },
  close: { position: 'absolute', alignSelf: 'center' },
  button: { backgroundColor: colors.panel },
})
