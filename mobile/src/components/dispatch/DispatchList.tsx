import type { ReactNode } from 'react'
import type { useDispatches } from '../../hooks/useDispatches'
import { apiErrorMessage } from '../../lib/apiErrorMessage'
import type { Dispatch } from '../../types/dispatch'
import Button from '../Button'
import CenterMessage, { CenterLoading } from '../CenterMessage'
import Logo from '../Logo'
import Notice from '../Notice'
import RefreshScroll from '../RefreshScroll'

interface DispatchListProps {
  query: ReturnType<typeof useDispatches>
  emptyMessage: string
  /** 불러온 출동이 1건 이상일 때 그릴 내용 */
  children: (dispatches: Dispatch[]) => ReactNode
}

/** 두 탭이 함께 쓰는 목록 틀. 불러오는 중·조회 실패·출동 없음을 보여 주고, 아래로 당기면 다시 조회한다 */
export default function DispatchList({ query, emptyMessage, children }: DispatchListProps) {
  const { data: dispatches, error, isFetching, isFetchNextPageError, refetch } = query

  return (
    <RefreshScroll onRefresh={refetch}>
      {dispatches === undefined ? (
        error === null ? (
          <CenterLoading label="출동 목록을 불러오는 중" />
        ) : (
          <CenterMessage
            message={apiErrorMessage(error, '출동 목록을 불러오지 못했습니다.')}
            action={
              <Button
                label="다시 시도"
                kind="outline"
                size="medium"
                disabled={isFetching}
                onPress={() => refetch()}
              />
            }
          />
        )
      ) : (
        <>
          {/* 다시 조회하지 못해도 이미 불러온 내용은 그대로 둔다 */}
          {error !== null && !isFetchNextPageError && <Notice message={apiErrorMessage(error)} />}
          {dispatches.length > 0 ? (
            children(dispatches)
          ) : (
            <CenterMessage message={emptyMessage} icon={<Logo size={44} tone="muted" />} />
          )}
        </>
      )}
    </RefreshScroll>
  )
}
