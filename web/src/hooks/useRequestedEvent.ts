import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { ApiError } from '../api/client.ts'
import { useEventDetail } from './useEventDetail.ts'
import type { PendingEvents } from './usePendingEvents.ts'

/**
 * 신규 이벤트 토스트 [보기]로 온 경우(/?event=<id>) 그 이벤트를 선택하고 쿼리를 지운다
 * 대기 목록은 그룹마다 20건씩 불러오므로, 목록에 없다고 이미 처리된 것으로 보지 않고 E-02로 확인한다
 * - 판단 대기(WAITING): 목록에 나올 때까지 다음 페이지를 불러와 선택한다 (목록에 있는 이벤트만 선택할 수 있음)
 * - 이미 처리됨, 조회할 수 없는 이벤트(4xx): W-03 상세로 보낸다. [뒤로]를 누르면 알림을 본 화면으로 돌아간다
 * - 목록이나 E-02가 서버·네트워크 오류: 처리 여부를 알 수 없으므로 선택 없이 대시보드에 머문다
 * - 확인하는 동안 선택이 바뀌면(사용자가 다른 이벤트를 고름 등) 요청을 취소하고 그 선택을 그대로 둔다
 * TODO(임시 규칙, #263): 화면설계서에는 "W-01에서 해당 이벤트 선택"만 있다
 */
export function useRequestedEvent(
  { needCheck, suspected, ordered, ready }: PendingEvents,
  selectedId: string | null,
  selectEvent: (eventId: string) => void,
) {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const requestedId = searchParams.get('event')

  // 요청이 생긴 순간의 선택. 이미 다른 이벤트를 보고 있었어도 요청한 이벤트로 바꾸고, 그 뒤에 바뀐 경우만 취소한다
  // 렌더 중 이전 값과 비교해 바로 고친다(effect로 한 번 더 그리지 않게)
  const [request, setRequest] = useState({ id: requestedId, selectedId })
  if (request.id !== requestedId) setRequest({ id: requestedId, selectedId })
  const selectionChanged = selectedId !== request.selectedId

  const listSettled = ready && !needCheck.isFetching && !suspected.isFetching
  const listFailed = needCheck.isError || suspected.isError
  const inList = ordered.some((e) => e.event_id === requestedId)

  // 다음 페이지를 불러오는 동안에도 켜 두어 E-02를 페이지마다 다시 조회하지 않는다
  const needDetail = requestedId != null && !selectionChanged && ready && !listFailed && !inList
  const { data: detail, error: detailError, isFetching: detailFetching } = useEventDetail(
    needDetail ? requestedId : null,
  )

  const clearRequest = useCallback(
    () =>
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev)
          next.delete('event')
          return next
        },
        { replace: true },
      ),
    [setSearchParams],
  )

  useEffect(() => {
    if (requestedId == null) return
    if (selectionChanged) {
      clearRequest()
      return
    }
    if (!listSettled) return
    if (inList) {
      selectEvent(requestedId)
      clearRequest()
      return
    }
    if (listFailed) {
      clearRequest()
      return
    }

    if (detailFetching) return
    const notReadable = detailError instanceof ApiError && detailError.status < 500
    if (notReadable || (detailError == null && detail != null && detail.review.status !== 'WAITING')) {
      navigate(`/events/${encodeURIComponent(requestedId)}`, { replace: true })
      return
    }
    if (detailError != null) {
      clearRequest()
      return
    }
    if (detail == null) return

    // 판단 대기인데 아직 불러오지 않은 쪽에 있음. 그 이벤트의 그룹부터 한 페이지씩 더 불러온다
    const groups = detail.priority === 'LOW' ? [suspected, needCheck] : [needCheck, suspected]
    const next = groups.find((g) => g.hasNextPage)
    if (next != null) void next.fetchNextPage({ cancelRefetch: false })
    else clearRequest()
  }, [
    requestedId,
    selectionChanged,
    listSettled,
    listFailed,
    inList,
    detail,
    detailError,
    detailFetching,
    needCheck,
    suspected,
    selectEvent,
    clearRequest,
    navigate,
  ])
}
