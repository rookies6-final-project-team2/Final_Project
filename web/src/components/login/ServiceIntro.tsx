import cameraImage from '../../assets/login-camera.webp'
import BrandLogo from '../BrandLogo.tsx'

/**
 * W-00 #1 서비스 소개 영역 (Figma 디자인 v0.3 "W-00_로그인" 왼쪽)
 * 제목과 설명 문장은 화면설계서 문구 대신 새로 정한 문구를 쓴다. 기능 3개 소개와 저작권 표기는 두지 않는다 (2026-12-28 결정)
 * TODO(배경 이미지, #266): 배경은 Figma AI로 만든 임시 이미지다. 바꿀 때는 왼쪽 340px 안의 글자 대비(4.5:1)를 다시 확인한다
 */
function ServiceIntro() {
  return (
    <section
      aria-label="서비스 소개"
      className="relative isolate flex w-11/20 shrink-0 flex-col border-r border-line bg-night px-14 py-12"
    >
      <img src={cameraImage} alt="" className="absolute inset-0 -z-10 size-full object-cover object-right" />
      {/* 글자 자리는 창 폭과 관계없이 늘 어둡게 덮는다 */}
      <div className="absolute inset-0 -z-10 bg-linear-to-r from-night from-[340px] to-transparent to-[640px]" />

      <BrandLogo />

      {/* 가운데보다 조금 위에 둔다 (Figma) */}
      <div className="my-auto pb-20">
        <p className="text-[34px] leading-[45px] font-bold">
          <span className="text-mute">감지를 넘어,</span>
          <br />
          상황을 이해하는 관제
        </p>
        <p className="mt-5 text-[15px] leading-6">
          AI가 이벤트를 탐지하고 VLM이 상황을 판정해
          <br />
          관제 요원의 결정을 돕습니다.
        </p>
      </div>
    </section>
  )
}

export default ServiceIntro
