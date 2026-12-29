import { useRef, useState, type FormEvent } from 'react'
import { loginFailure, useLogin, type LoginFailure } from '../../hooks/useLogin.ts'
import { UNSUPPORTED_MESSAGE } from '../../lib/apiErrorMessage.ts'
import SampleBadge from './SampleBadge.tsx'

const FAILURE_MESSAGES: Record<LoginFailure, string> = {
  // 화면설계서 W-00 #3
  credentials: '아이디 또는 비밀번호가 올바르지 않습니다.',
  // TODO(임시 문구, #266): 관제 요원이 아닌 계정의 안내는 화면설계서에 없다
  role: '관제 요원 계정만 사용할 수 있습니다.',
  unsupported: UNSUPPORTED_MESSAGE,
  // 화면설계서 6장 "서버 오류". 입력하던 자리에서 볼 수 있게 토스트 대신 칸 아래에 둔다
  failed: '일시적인 오류가 발생했습니다. 다시 시도하십시오.',
}

/** 화면설계서 3.6 */
const SESSION_EXPIRED_MESSAGE = '로그인이 만료되었습니다. 다시 로그인하십시오.'

interface LoginFormProps {
  /** 로그인이 만료되어 이 화면으로 왔는지 */
  sessionExpired: boolean
}

const labelClass = 'mb-2.5 block text-xs text-mute'

function inputClass(invalid: boolean): string {
  return `h-11 w-full rounded-xl border bg-night px-3.5 text-sm text-ivory placeholder:text-faint focus:outline-none ${
    invalid ? 'border-red' : 'border-field-line focus:border-ivory'
  }`
}

/** W-00 #2~#4 로그인 입력 (Figma 디자인 v0.3 "W-00_로그인" 오른쪽) */
function LoginForm({ sessionExpired }: LoginFormProps) {
  const [loginId, setLoginId] = useState('')
  const [password, setPassword] = useState('')
  const passwordRef = useRef<HTMLInputElement>(null)
  const loginMutation = useLogin()

  const failure = loginFailure(loginMutation.error)
  const isPending = loginMutation.isPending
  const canSubmit = loginId !== '' && password !== '' && !isPending

  /** 다시 입력하기 시작하면 이전 실패 안내를 지운다 */
  const clearFailure = () => {
    if (failure != null) loginMutation.reset()
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!canSubmit) return
    loginMutation.mutate(
      { login_id: loginId, password },
      {
        onError: (error) => {
          // 아이디·비밀번호가 다르면 비밀번호만 비우고 바로 다시 입력하게 한다
          if (loginFailure(error) !== 'credentials') return
          setPassword('')
          passwordRef.current?.focus()
        },
      },
    )
  }

  return (
    <form onSubmit={submit} className="w-[380px]">
      <h1 className="text-2xl leading-[29px] font-bold">로그인</h1>
      {/* TODO(임시 문구, #266): Figma 시안의 예시 문구. 배포 전에 확정한다 */}
      <p className="mt-3 text-[13px] leading-4 text-mute">
        관제 요원 계정으로 로그인하십시오. <SampleBadge />
      </p>

      {sessionExpired && (
        <p
          role="alert"
          className="mt-5 rounded-xl border border-amber/60 bg-amber/10 px-3.5 py-3 text-[13px] leading-4 font-bold text-amber"
        >
          {SESSION_EXPIRED_MESSAGE}
        </p>
      )}

      <div className="mt-6">
        <label htmlFor="login-id" className={labelClass}>
          아이디
        </label>
        <input
          id="login-id"
          type="text"
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          autoFocus
          placeholder="아이디 입력"
          value={loginId}
          readOnly={isPending}
          onChange={(e) => {
            setLoginId(e.target.value)
            clearFailure()
          }}
          className={inputClass(false)}
        />
      </div>

      <div className="mt-5">
        <label htmlFor="login-password" className={labelClass}>
          비밀번호
        </label>
        <input
          ref={passwordRef}
          id="login-password"
          type="password"
          autoComplete="current-password"
          placeholder="비밀번호 입력"
          value={password}
          readOnly={isPending}
          onChange={(e) => {
            setPassword(e.target.value)
            clearFailure()
          }}
          aria-invalid={failure === 'credentials'}
          aria-describedby="login-error"
          className={inputClass(failure === 'credentials')}
        />
      </div>

      {/* 안내가 생겨도 버튼이 밀리지 않게 자리를 늘 비워 둔다 */}
      <p id="login-error" role="alert" className="mt-3 mb-6 min-h-4 text-xs leading-4 text-type-alert">
        {failure != null && FAILURE_MESSAGES[failure]}
      </p>

      <button
        type="submit"
        disabled={!canSubmit}
        className="h-11 w-full rounded-full bg-ivory text-sm font-bold text-night hover:bg-ivory/85 disabled:cursor-not-allowed disabled:opacity-40"
      >
        {isPending ? '로그인 중…' : '로그인'}
      </button>

      {/* TODO(임시 문구, #266): Figma 시안의 예시 문구. 계정 발급·초기화 방법이 정해지면 고친다 */}
      <p className="mt-6 border-t border-line pt-4 text-xs leading-4 text-faint">
        계정 발급과 비밀번호 초기화는 관리자에게 문의하십시오. <SampleBadge />
      </p>
    </form>
  )
}

export default LoginForm
