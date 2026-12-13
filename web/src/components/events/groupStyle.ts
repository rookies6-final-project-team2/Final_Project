// 이벤트 그룹 색 (화면설계서 3.4 그룹). W-01 처리할 이벤트와 W-02 이벤트 목록이 함께 쓴다
// 제목 줄의 색 네모·제목 글자·건수 배지에만 쓰고, 행·카드는 그룹과 관계없이 같은 색으로 그린다

export type GroupTone = 'red' | 'amber' | 'neutral'

/** 판단 완료(neutral)는 mute 제목, raised 배지 + mute 숫자 */
export const GROUP_STYLE: Record<GroupTone, { marker: string; title: string; badge: string }> = {
  red: { marker: 'bg-red', title: 'text-red', badge: 'bg-red/15 text-red' },
  amber: { marker: 'bg-amber', title: 'text-amber', badge: 'bg-amber/15 text-amber' },
  neutral: { marker: 'bg-faint', title: 'text-mute', badge: 'bg-raised text-mute' },
}
