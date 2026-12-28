import { useEffect, useRef, type RefObject } from 'react'

interface LoadMoreSentinelProps {
  /** 끝을 감지할 스크롤 상자. 없으면 화면(페이지 스크롤) 기준 */
  rootRef?: RefObject<HTMLElement | null>
  hasNextPage: boolean
  isFetchingNextPage: boolean
  isFetchNextPageError: boolean
  fetchNextPage: () => void
}

// 그룹 끝 표시. 화면에 보이면 다음 페이지를 불러온다 (화면설계서 W-02 #14 무한 스크롤)
function LoadMoreSentinel({
  rootRef,
  hasNextPage,
  isFetchingNextPage,
  isFetchNextPageError,
  fetchNextPage,
}: LoadMoreSentinelProps) {
  const ref = useRef<HTMLDivElement>(null)
  // 렌더마다 바뀌는 콜백 때문에 관찰을 다시 시작하지 않도록 최신 함수만 ref에 둔다
  const fetchRef = useRef(fetchNextPage)
  useEffect(() => {
    fetchRef.current = fetchNextPage
  }, [fetchNextPage])

  // 실패한 뒤에는 자동으로 다시 부르지 않고 [다시 시도]를 기다린다
  const autoLoad = hasNextPage && !isFetchingNextPage && !isFetchNextPageError

  useEffect(() => {
    const el = ref.current
    if (!el || !autoLoad) return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) fetchRef.current()
      },
      // 상자 안 스크롤이면 그 상자, 아니면 화면 기준. 끝에 조금 못 미쳐서 미리 부른다
      { root: rootRef?.current ?? null, rootMargin: '120px 0px' },
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [autoLoad, rootRef])

  if (!hasNextPage) return null

  return (
    <div ref={ref} className="flex h-10 items-center gap-3 px-3.5 text-xs text-mute">
      {isFetchNextPageError ? (
        <>
          <span className="text-type-alert">다음 목록을 불러오지 못했습니다.</span>
          <button
            type="button"
            onClick={fetchNextPage}
            className="h-8 rounded-full border border-line2 px-4 font-bold text-ivory hover:bg-line"
          >
            다시 시도
          </button>
        </>
      ) : (
        <span>더 불러오는 중입니다.</span>
      )}
    </div>
  )
}

export default LoadMoreSentinel
