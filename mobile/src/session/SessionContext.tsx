import { createContext, use, useState, type ReactNode } from 'react'

interface Session {
  isLoggedIn: boolean
  logIn: () => void
  logOut: () => void
}

const SessionContext = createContext<Session | null>(null)

/**
 * 로그인 여부. 지금은 앱을 켜 둔 동안만 기억한다
 * TODO(로그인, #278): 로그인 화면을 만들 때 A-01·A-02·A-03과 연결한다
 */
export function SessionProvider({ children }: { children: ReactNode }) {
  const [isLoggedIn, setIsLoggedIn] = useState(false)
  return (
    <SessionContext
      value={{ isLoggedIn, logIn: () => setIsLoggedIn(true), logOut: () => setIsLoggedIn(false) }}
    >
      {children}
    </SessionContext>
  )
}

export function useSession(): Session {
  const session = use(SessionContext)
  if (!session) throw new Error('useSession은 SessionProvider 안에서만 쓸 수 있습니다.')
  return session
}
