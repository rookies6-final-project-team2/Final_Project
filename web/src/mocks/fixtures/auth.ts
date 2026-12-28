import type { AuthUser } from '../../types/auth.ts'

// 화면 확인용 시험 계정 (mock 전용. 실제 계정이 아니며 백엔드에는 없다)
// 응답 형식은 API 설계서 9장 A-01

export interface MockAccount {
  login_id: string
  password: string
  user: AuthUser
}

export const mockAccounts: MockAccount[] = [
  {
    login_id: 'operator01',
    password: 'mock-operator',
    user: { user_id: '26600000-0000-4000-8000-000000000001', name: '관제요원1', role: 'OPERATOR' },
  },
  // 관제 웹을 쓸 수 없는 역할 확인용
  {
    login_id: 'responder01',
    password: 'mock-responder',
    user: { user_id: '26600000-0000-4000-8000-000000000002', name: '출동요원1', role: 'RESPONDER' },
  },
]
