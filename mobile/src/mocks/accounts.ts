import type { AuthUser } from '../types/auth'

/** 계정마다 보이는 출동이 다르다. 상황을 바꿔 보려면 다른 계정으로 로그인한다 */
export type Scenario =
  /** 진행 중 1건(이벤트 2개), 처리 완료 여러 건 */
  | 'normal'
  /** 배치된 출동 없음 */
  | 'empty'
  /** 로그인하고 잠시 동안 목록 조회 실패. 그 뒤에는 normal과 같다 */
  | 'unstable'
  /** 요약 없음, 긴 이름, 문서에 없는 이벤트 종류 */
  | 'edge'

interface MockAccount {
  loginId: string
  user: AuthUser
  scenario: Scenario
}

/** mock에서만 쓰는 비밀번호. 실제 계정과 관계없다 */
export const MOCK_PASSWORD = 'test1234'

export const mockAccounts: MockAccount[] = [
  account('responder01', '출동요원1', 'RESPONDER', 'normal'),
  account('responder02', '출동요원2', 'RESPONDER', 'empty'),
  account('responder03', '출동요원3', 'RESPONDER', 'unstable'),
  account('responder04', '출동요원4', 'RESPONDER', 'edge'),
  // 관제 요원. 이 앱을 쓸 수 없는 계정을 확인할 때 쓴다
  account('operator01', '관제요원1', 'OPERATOR', 'empty'),
]

function account(
  loginId: string,
  name: string,
  role: AuthUser['role'],
  scenario: Scenario,
): MockAccount {
  return { loginId, user: { user_id: loginId, name, role }, scenario }
}
