import type { useDispatches } from '../../hooks/useDispatches'
import ActiveDispatchCard from './ActiveDispatchCard'
import DispatchList from './DispatchList'

/** 진행 중 탭 */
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
