import type { UseQueryResult } from '@tanstack/react-query'
import { Link } from 'react-router'
import { EVENT_NOT_FOUND_MESSAGE, isInvalidParameter, notFoundMessage } from '../../lib/apiErrorMessage.ts'
import type { EventDetail } from '../../types/eventDetail.ts'

interface DetailPageStateProps {
  /** E-02 조회 결과. data가 없을 때만 쓴다 */
  query: UseQueryResult<EventDetail>
}

/**
 * 서버 오류 안내 (화면설계서 6장 "서버 오류" 문구)
 * TODO(임시 규칙, #164): 6장은 토스트로 정했지만 상세를 못 불러오면 보일 것이 없어 화면 가운데에 [다시 시도]와 함께 둔다
 */
const SERVER_ERROR_MESSAGE = '일시적인 오류가 발생했습니다. 다시 시도하십시오.'

const buttonClass = 'h-9 rounded-full border border-line2 px-5 text-sm font-bold text-ivory hover:bg-line'

// E-02를 받기 전·받지 못했을 때 화면 (화면설계서 6장)
// - 404 EVENT_NOT_FOUND: "해당 이벤트가 없습니다." + [이벤트 목록]
// - 400 INVALID_PARAMETER(event_id가 UUID 형식이 아님, API 설계서 7.2): 404와 같게 표시. 화면설계서 6장에는 400 행이 없다
// - 그 밖의 오류: 서버 오류 문구 + [다시 시도]
function DetailPageState({ query }: DetailPageStateProps) {
  const notFound = !query.isError
    ? null
    : isInvalidParameter(query.error)
      ? EVENT_NOT_FOUND_MESSAGE
      : notFoundMessage(query.error)

  return (
    <div className="flex min-h-[360px] flex-col items-center justify-center gap-4 rounded-xl border border-line2 bg-panel px-6 text-center">
      {query.isPending ? (
        <p className="text-sm text-mute">불러오는 중입니다.</p>
      ) : notFound != null ? (
        <>
          <p role="alert" className="text-sm text-ivory">
            {notFound}
          </p>
          <Link to="/events" className={`${buttonClass} inline-flex items-center`}>
            이벤트 목록
          </Link>
        </>
      ) : (
        <>
          <p role="alert" className="text-sm text-ivory">
            {SERVER_ERROR_MESSAGE}
          </p>
          <button type="button" onClick={() => void query.refetch()} className={buttonClass}>
            다시 시도
          </button>
        </>
      )}
    </div>
  )
}

export default DetailPageState
