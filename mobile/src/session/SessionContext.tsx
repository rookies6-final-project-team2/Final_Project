import { createContext, use, useState, type ReactNode } from 'react'
import type { AuthUser } from '../types/auth'

interface Session {
  /** 로그인한 사용자. 로그인하지 않았으면 null */
  user: AuthUser | null
  setUser: (user: AuthUser | null) => void
}

const SessionContext = createContext<Session | null>(null)

/**
 * 로그인한 사용자를 앱 전체에 알린다. 지금은 앱을 켜 둔 동안만 기억한다
 * TODO(로그인 유지, #286): 앱 로그인 방식이 정해지면 다시 열 때 A-03으로 확인한다 (화면설계서 3.6)
 */
export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  return <SessionContext value={{ user, setUser }}>{children}</SessionContext>
}

export function useSession(): Session {
  const session = use(SessionContext)
  if (!session) throw new Error('useSession은 SessionProvider 안에서만 쓸 수 있습니다.')
  return session
}
