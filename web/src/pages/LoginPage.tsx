import { useNavigate } from 'react-router'
import LoginForm from '../components/login/LoginForm.tsx'
import ServiceIntro from '../components/login/ServiceIntro.tsx'

// W-00 로그인 (화면설계서 5장). 공통 헤더 없이 표시한다
function LoginPage() {
  const navigate = useNavigate()

  return (
    // 공통 헤더(본문 main)를 쓰지 않으므로 화면 자체를 main으로 둔다
    <main className="flex min-h-screen min-w-[1260px] bg-night">
      <ServiceIntro />
      <div className="flex grow items-center justify-center py-12">
        {/* 로그인하면 늘 대시보드로 간다 (화면설계서 2.1) */}
        <LoginForm onSuccess={() => navigate('/', { replace: true })} />
      </div>
    </main>
  )
}

export default LoginPage
