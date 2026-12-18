import type { OperatorLabelInfo } from '../../types/eventDetail.ts'

// L-01로 저장한 라벨 상세 (탭 안 저장소, API 설계서 7.5)
// 라벨 값(PERSON·FALSE_POSITIVE)은 목록 mock(mockEvents)의 operator_label에 두고,
// E-01에 없는 오탐 종류·메모·기록자·시각만 여기에 둔다. E-02 상세(toEventDetail)가 읽는다
// 페이지를 새로고침하면 처음 값(비어 있음)으로 돌아간다
export const storedLabelDetails = new Map<string, Omit<OperatorLabelInfo, 'label'>>()
