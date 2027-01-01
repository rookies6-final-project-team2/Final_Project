/** 서비스 로고: 빨간 테두리 원 + 가운데 빨간 점, "VLM 영상 관제" (Figma 디자인 v0.3) */
function BrandLogo() {
  return (
    <span className="flex items-center gap-2.5">
      <span
        aria-hidden
        className="flex size-[22px] items-center justify-center rounded-full border-2 border-red"
      >
        <span className="size-2 rounded-full bg-red" />
      </span>
      <span className="text-base font-bold">VLM 영상 관제</span>
    </span>
  )
}

export default BrandLogo
