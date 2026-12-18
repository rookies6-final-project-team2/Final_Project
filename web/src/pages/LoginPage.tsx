// W-00 로그인 (화면설계서 5장). 공통 헤더 없이 표시, 1차는 인증 없이 화면만
function LoginPage() {
  return (
    // 공통 헤더(본문 main)를 쓰지 않으므로 화면 자체를 main으로 둔다
    <main className="min-h-screen min-w-[1280px] bg-night px-6 py-6">
      <h1 className="text-xl font-bold">로그인</h1>
    </main>
  )
}

export default LoginPage
