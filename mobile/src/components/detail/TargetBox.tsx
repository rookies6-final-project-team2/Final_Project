import { View } from 'react-native'
import { colors } from '../../theme/colors'
import type { EventSnapshot } from '../../types/event'

/** 사진 위의 대상 박스. 번호나 신뢰도는 붙이지 않는다 (화면설계서 3.1) */
export default function TargetBox({ bbox: [x1, y1, x2, y2] }: Pick<EventSnapshot, 'bbox'>) {
  return (
    <View
      style={{
        position: 'absolute',
        left: `${x1 * 100}%`,
        top: `${y1 * 100}%`,
        width: `${(x2 - x1) * 100}%`,
        height: `${(y2 - y1) * 100}%`,
        borderWidth: 2,
        borderColor: colors.red,
      }}
    />
  )
}
