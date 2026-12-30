import { useEffect, useState, type ReactNode } from 'react'
import { Image, Pressable, StyleSheet, View } from 'react-native'
import { NO_SNAPSHOT } from '../../lib/eventDetailDisplay'
import { formatKstTime } from '../../lib/time'
import { colors } from '../../theme/colors'
import type { EventSnapshot } from '../../types/event'
import AppText from '../AppText'
import SnapshotViewer from './SnapshotViewer'
import TargetBox from './TargetBox'

/** 불러오지 못한 사진을 다시 조회하는 간격과 횟수 (화면설계서 M-02 4번) */
const RETRY_INTERVAL_MS = 5000
const MAX_RETRIES = 3

/** 사진 크기를 알기 전에 쓰는 가로세로 비율. 카메라 영상과 같다 */
const DEFAULT_RATIO = 16 / 9

interface SnapshotProps {
  snapshot: EventSnapshot
  onRefetch: () => Promise<unknown>
}

/** 근거 스냅샷과 대상 1명의 박스. 누르면 크게 보여 준다 (화면설계서 M-02 3·4번) */
export default function Snapshot({ snapshot, onRefetch }: SnapshotProps) {
  const { ts, url, bbox } = snapshot
  const [status, setStatus] = useState<'loading' | 'ready' | 'failed'>('loading')
  const [retries, setRetries] = useState(0)
  const [ratio, setRatio] = useState(DEFAULT_RATIO)
  const [isViewerOpen, setIsViewerOpen] = useState(false)

  // 업로드 전이면 403·404가 온다. 상세를 다시 조회해 새 주소로 한 번 더 불러온다
  useEffect(() => {
    if (status !== 'failed' || retries >= MAX_RETRIES) return
    let isCancelled = false
    const timer = setTimeout(async () => {
      await onRefetch()
      if (isCancelled) return
      setRetries(retries + 1)
      setStatus('loading')
    }, RETRY_INTERVAL_MS)
    return () => {
      isCancelled = true
      clearTimeout(timer)
    }
  }, [status, retries, onRefetch])

  if (status === 'failed') {
    return (
      <SnapshotFrame
        message={retries < MAX_RETRIES ? '이미지를 준비하는 중입니다.' : NO_SNAPSHOT}
      />
    )
  }

  const isReady = status === 'ready'
  return (
    <>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={`근거 스냅샷, ${formatKstTime(ts)}, 크게 보기`}
        disabled={!isReady}
        onPress={() => setIsViewerOpen(true)}
      >
        {/* 다시 시도하는 동안에도 사진이 나올 때까지는 준비 중 안내를 남긴다 */}
        <SnapshotFrame
          ratio={ratio}
          message={!isReady && retries > 0 ? '이미지를 준비하는 중입니다.' : undefined}
        >
          <Image
            source={{ uri: url }}
            onLoad={({ nativeEvent: { source } }) => {
              if (source.width > 0 && source.height > 0) setRatio(source.width / source.height)
              setStatus('ready')
            }}
            onError={() => setStatus('failed')}
            style={StyleSheet.absoluteFill}
          />
          {isReady && (
            <>
              <TargetBox bbox={bbox} />
              <View style={[styles.tag, styles.time]}>
                <AppText variant="caption">근거 스냅샷 · {formatKstTime(ts)}</AppText>
              </View>
              <View style={[styles.tag, styles.hint]}>
                <AppText variant="caption">눌러서 크게 보기</AppText>
              </View>
            </>
          )}
        </SnapshotFrame>
      </Pressable>
      <SnapshotViewer
        visible={isViewerOpen}
        snapshot={snapshot}
        ratio={ratio}
        onClose={() => setIsViewerOpen(false)}
      />
    </>
  )
}

interface SnapshotFrameProps {
  ratio?: number
  message?: string
  children?: ReactNode
}

/** 사진 자리. 사진이 없어도 같은 크기로 두고 안내를 보여 준다 */
export function SnapshotFrame({ ratio = DEFAULT_RATIO, message, children }: SnapshotFrameProps) {
  return (
    <View style={[styles.frame, { aspectRatio: ratio }]}>
      {message !== undefined && (
        <AppText variant="sub" color="mute" accessibilityLiveRegion="polite">
          {message}
        </AppText>
      )}
      {children}
    </View>
  )
}

const styles = StyleSheet.create({
  frame: {
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
    borderRadius: 10,
    borderWidth: 1,
    borderColor: colors.line2,
    backgroundColor: colors.panel,
  },
  tag: {
    position: 'absolute',
    paddingHorizontal: 10,
    paddingVertical: 3,
    borderRadius: 999,
    backgroundColor: colors.nightShade80,
  },
  time: { top: 8, left: 8 },
  hint: { right: 8, bottom: 8 },
})
