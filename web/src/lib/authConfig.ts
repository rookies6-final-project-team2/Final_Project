/**
 * 로그인 확인을 켤지. VITE_ENABLE_AUTH가 'true'일 때만 켠다 (기본 꺼짐)
 * 꺼져 있으면 로그인 없이 모든 화면을 쓴다. 화면만 막는 값이며 접근 제한은 백엔드가 한다
 * TODO(백엔드 확인, #266): 백엔드 A-01~A-04가 나오면 켜고, 안정되면 이 값을 없앤다
 */
export const AUTH_ENABLED = import.meta.env.VITE_ENABLE_AUTH === 'true'
