import { Link, useParams } from 'react-router'
import VlmVerdictPanel from '../components/dashboard/VlmVerdictPanel.tsx'
import DetailPageState from '../components/detail/DetailPageState.tsx'
import DispatchInfoCard from '../components/detail/DispatchInfoCard.tsx'
import EventClipPlayer from '../components/detail/EventClipPlayer.tsx'
import EventDetailHeader from '../components/detail/EventDetailHeader.tsx'
import EventInfoCard from '../components/detail/EventInfoCard.tsx'
import ReviewDecisionCard from '../components/detail/ReviewDecisionCard.tsx'
import { useEventDetail } from '../hooks/useEventDetail.ts'
import { useRoiConfig } from '../hooks/useRoiConfig.ts'
import { shortId } from '../lib/eventDetailDisplay.ts'

// W-03 이벤트 상세 (화면설계서 W-03 #1~#9, Figma 디자인 v0.3 "W-03_이벤트상세")
// 왼쪽: 녹화 영상(#3~#5) / 오른쪽: 이벤트 정보(#6) · VLM 판정(#7) · 관제 판단(#8) · 출동 정보(#9, 출동 확정 후)
// 이벤트 정보는 Figma에서 영상 아래지만 스크롤 없이 함께 보이도록 오른쪽 맨 위에 둔다(2026-12-28 결정, #263)
// 오른쪽 열 폭은 Figma 1440 기준 420. 화면 폭에 따라 380~480 사이로 늘어나고 왼쪽 열이 나머지를 쓴다. 세로는 스크롤
// ROI명·감시 구역은 R-01. 불러오지 못하면 roi_id를 그대로 쓰고 감시 구역은 그리지 않는다
// 녹화 영상은 이벤트마다 새로 만든다(key). 묶인 이벤트 링크로 옮겨도 재생 상태가 이어지지 않는다
function EventDetailPage() {
  const { eventId = '' } = useParams()
  const query = useEventDetail(eventId)
  const detail = query.data
  const rois = useRoiConfig(detail?.camera_id ?? null)
  const roi = rois.data?.rois.find((r) => r.roi_id === detail?.roi_id) ?? null
  const roiName = roi?.name ?? detail?.roi_id ?? '—'

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        {/* 이동 경로 (화면설계서 W-03 #1) */}
        <nav aria-label="이동 경로" className="text-xs text-faint">
          <Link to="/events" className="hover:text-ivory">
            이벤트 목록
          </Link>
          <span aria-hidden> / </span>
          <span title={eventId} className="tabular-nums">
            {shortId(eventId)}
          </span>
        </nav>
        {detail != null ? (
          <EventDetailHeader detail={detail} roiName={roiName} />
        ) : (
          <h1 className="sr-only">이벤트 상세</h1>
        )}
      </div>

      {detail == null ? (
        <DetailPageState query={query} />
      ) : (
        <div className="grid grid-cols-[minmax(0,1fr)_clamp(380px,29vw,480px)] items-start gap-4">
          <section aria-label="녹화 영상" className="min-w-0 rounded-xl border border-line2 bg-panel p-3.5">
            <EventClipPlayer key={detail.event_id} detail={detail} refetch={query.refetch} roi={roi} />
          </section>

          <div className="flex min-w-0 flex-col gap-3 screen-tall:gap-4">
            <EventInfoCard detail={detail} roiName={roiName} />
            <div className="rounded-xl border border-line2 bg-panel px-[18px] py-3 screen-tall:py-4">
              <VlmVerdictPanel query={query} heading="h2" />
            </div>
            <ReviewDecisionCard detail={detail} />
            {detail.dispatch != null && <DispatchInfoCard detail={detail} dispatch={detail.dispatch} />}
          </div>
        </div>
      )}
    </div>
  )
}

export default EventDetailPage
