import { useMutation } from '@tanstack/react-query'
import { logout } from '../api/auth'
import { useSession } from '../session/SessionContext'

/** A-02 로그아웃. 실패하면 로그인한 상태를 그대로 둔다 (화면설계서 6장) */
export function useLogout() {
  const { setUser } = useSession()
  return useMutation({ mutationFn: logout, onSuccess: () => setUser(null) })
}
