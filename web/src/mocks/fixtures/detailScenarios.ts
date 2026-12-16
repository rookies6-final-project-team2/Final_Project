import type { EventDetail } from '../../types/eventDetail.ts'

// 화면 확인용 추가 데이터 (원본 mock 아님): W-03 이벤트 상세의 녹화 영상 상태
// toEventDetail(fixtures/eventDetails.ts)이 만든 E-02 상세에서 목록(E-01)에 없는 필드(clip)만 바꾼다. 목록 화면은 그대로다
// 상태 문구는 화면설계서 4.3·6장, clip 구조는 API 설계서 7.2
//
// W-03 확인용 이벤트 (주소 /events/{event_id})
// | event_id 앞 8자리 | 확인할 내용 |
// |---|---|
// | bddca21e | 침입 · 판단 대기. 녹화 공백 1개(구간 2개, 시간축 빗금) |
// | 4e2ab6fd | 침입 · 진행 중(종료 표시 없음) |
// | 4eb0f131 | 이탈 · 발생과 종료가 같은 시각("발생·종료") |
// | c4e7b913 | 쓰러짐 · 녹화 반영 중(recording), VLM 판정 중 |
// | 3f1c2a9e | 침입 · 출동 안 함, 보관 기간 만료(expired) |
// | 5dfdc664 | 침입 · 판단 대기, 녹화 없음(unavailable), VLM 판정 실패(TIMEOUT) |
// | 70a70e88 | 이탈 · 출동 중(SENT), 인상착의 생성 중 |
// | 197badd0 | 배회 · 출동 중(SENT), 출동 권고, 구간 판정 인상착의 |
// | f8a259ff | 침입 · 처리 완료(COMPLETED), 인상착의 결과 |
// | 7a7b3a92 · 7601d1d6 · ec284771 | 쓰러짐 확인 + 출동 권고 / 쓰러짐 오탐 의심 / 배회 상황 요약(출동 불필요) |
// | 2c086a6a · 40ec398d | 침입 오탐 의심(NOT_PERSON) / 침입 VLM 판정 실패(FAILED) |
// | 00000000-0000-4000-8000-000000000500 | E-02 500 (handlers/events.ts) |
// | 그 밖의 없는 ID | E-02 404 EVENT_NOT_FOUND |
// 녹화가 ready인 이벤트는 MSW에 영상이 없어 E-04가 502(UPSTREAM_ERROR)다. 실제 재생은 백엔드 W-03 개발용 조회 서버로 확인한다

const SEC = 1000

type ClipPatch = (detail: EventDetail) => Pick<EventDetail, 'clip'>

const noRecording =
  (status: string): ClipPatch =>
  (detail) => ({
    clip: detail.clip && { ...detail.clip, status, segments: [], gaps: [] },
  })

export const detailScenarios: Record<string, ClipPatch> = {
  // 발생 3초 뒤부터 3초 동안 녹화 공백
  'bddca21e-6aa7-44ec-874d-5100586b5a58': (detail) => {
    if (detail.clip == null) return { clip: null }
    const gap = { start_at: detail.started_at + 3 * SEC, end_at: detail.started_at + 6 * SEC }
    return {
      clip: {
        ...detail.clip,
        segments: [
          { start_at: detail.clip.start_at, end_at: gap.start_at },
          { start_at: gap.end_at, end_at: detail.clip.end_at },
        ],
        gaps: [gap],
      },
    }
  },
  'c4e7b913-5a2f-4d86-b0e1-9f3a7c2d8e45': noRecording('recording'),
  '3f1c2a9e-6b1d-4c3e-9a51-2d7c0f8e4b11': noRecording('expired'),
  '5dfdc664-b416-417a-82e4-5e71dd73c3eb': noRecording('unavailable'),
}

/** 화면 확인용: E-02가 500을 돌려주는 이벤트 ID (handlers/events.ts) */
export const DETAIL_SERVER_ERROR_EVENT_ID = '00000000-0000-4000-8000-000000000500'
