import { useNow } from '../../hooks/useNow.ts'
import { cameraModeLabel, endReasonLabel } from '../../lib/eventDetailDisplay.ts'
import { formatDwell, formatKstTime } from '../../lib/time.ts'
import type { EventDetail } from '../../types/eventDetail.ts'
import { DetailCard, InfoRows } from './DetailCard.tsx'

interface EventInfoCardProps {
  detail: EventDetail
  /** R-01 rois[].name. 찾지 못하면 roi_id */
  roiName: string
}

// 이벤트 정보 (화면설계서 W-03 #6, Figma 디자인 v0.3 "W-03_이벤트상세")
// 카메라(주간·IR), ROI·대상, 진입·발생 시각, 종료(사유), 체류 시간
// 체류 시간은 W-01 선택 영역과 같은 규칙: entered_at ~ ended_at, 진행 중이면 지금까지(1초마다 갱신)
function EventInfoCard({ detail, roiName }: EventInfoCardProps) {
  const ongoing = detail.ended_at == null
  const now = useNow(ongoing)
  const reason = endReasonLabel(detail.end_reason)

  return (
    <DetailCard titleId="event-info-title" title="이벤트 정보" dense>
      <InfoRows
        rows={[
          {
            label: '카메라',
            value: `${detail.camera_name ?? detail.camera_id} (${detail.camera_id}) · ${cameraModeLabel(detail.is_ir)}`,
          },
          { label: 'ROI · 대상', value: `${roiName} · 대상 #${detail.track_id}` },
          {
            label: '진입 · 발생 시각',
            value: `${formatKstTime(detail.entered_at)} · ${formatKstTime(detail.started_at)}`,
          },
          ongoing
            ? { label: '종료', value: '진행 중', muted: true }
            : {
                label: '종료',
                value: reason ? `${formatKstTime(detail.ended_at)} · ${reason}` : formatKstTime(detail.ended_at),
              },
          { label: '체류 시간', value: formatDwell((detail.ended_at ?? now) - detail.entered_at) },
        ]}
      />
    </DetailCard>
  )
}

export default EventInfoCard
