// 펼침 표시 ⌄. 펼치면 위아래가 뒤집힌다
// colorClass: 아이콘 색 (기본 ivory). 부모 글자색을 따르려면 'text-current'
function Chevron({
  open,
  colorClass = 'text-ivory',
}: {
  open: boolean
  colorClass?: string
}) {
  return (
    <svg
      aria-hidden
      viewBox="0 0 10 10"
      className={`size-2.5 shrink-0 ${colorClass} transition-transform ${open ? 'rotate-180' : ''}`}
    >
      <path
        d="M2 3.5 5 6.5 8 3.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export default Chevron
