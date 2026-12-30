import { useState } from 'react'
import type { useDispatches } from '../../hooks/useDispatches'
import BottomBar from '../BottomBar'
import Button from '../Button'
import ActiveDispatchCard from './ActiveDispatchCard'
import CompleteDispatchDialog, { type CompleteTarget } from './CompleteDispatchDialog'
import DispatchList from './DispatchList'

/**
 * 진행 중 탭
 * 미완료 출동이 없는 요원에게만 배치되어 최대 1건이므로(API 설계서 8장) [더 보기]를 두지 않고,
 * [처리 완료]는 상세 화면처럼 맨 아래에 하나만 고정한다
 */
export default function ActiveDispatches({ query }: { query: ReturnType<typeof useDispatches> }) {
  const [target, setTarget] = useState<CompleteTarget | null>(null)
  const dispatch = query.data?.[0]
  return (
    <>
      <DispatchList query={query} emptyMessage="배치된 출동이 없습니다.">
        {(dispatches) =>
          dispatches.map((item) => <ActiveDispatchCard key={item.dispatch_id} dispatch={item} />)
        }
      </DispatchList>
      {dispatch && (
        <BottomBar>
          <Button
            label="처리 완료"
            onPress={() =>
              setTarget({
                dispatchId: dispatch.dispatch_id,
                type: dispatch.events[0]?.type,
                cameraName: dispatch.camera_name,
                eventCount: dispatch.events.length,
              })
            }
          />
        </BottomBar>
      )}
      <CompleteDispatchDialog target={target} onClose={() => setTarget(null)} />
    </>
  )
}
