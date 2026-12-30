import type { useDispatches } from '../../hooks/useDispatches'
import ActiveDispatchCard from './ActiveDispatchCard'
import DispatchList from './DispatchList'

/**
 * 진행 중 탭
 * 미완료 출동이 없는 요원에게만 배치되어 최대 1건이므로(API 설계서 8장) [더 보기]를 두지 않는다
 */
export default function ActiveDispatches({ query }: { query: ReturnType<typeof useDispatches> }) {
  return (
    <DispatchList query={query} emptyMessage="배치된 출동이 없습니다.">
      {(dispatches) =>
        dispatches.map((dispatch) => (
          <ActiveDispatchCard key={dispatch.dispatch_id} dispatch={dispatch} />
        ))
      }
    </DispatchList>
  )
}
