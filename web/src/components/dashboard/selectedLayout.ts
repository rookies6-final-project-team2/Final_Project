import type { CSSProperties } from 'react'

/**
 * 이벤트 선택 상태(SelectedEventView)의 큰 영상 + 오른쪽 열 배치. 카메라 크게 보기는 쓰지 않는다(CameraFocusView)
 * 큰 영상 기둥(탭 줄 포함) 폭 --video-w. 오른쪽 열 기준 폭 clamp(260px, 20vw, 340px)과 간격 12px를 먼저 비워 둔 폭,
 * (본문 높이 − 탭 줄 48px) × 16/9 중 작은 값. cqw·cqh는 이 변수를 쓰는 자식 기준이라 본문 상자 크기다
 * 썸네일 줄(CameraThumbnailRow)은 같은 식으로 큰 영상 크기를 미리 계산해 남는 높이만 가져간다
 * 오른쪽 열은 그 옆에 남는 폭을 모두 가져가되 260~480px. 480px를 넘는 남는 폭은 패널 오른쪽 끝에 빈 공간으로 둔다
 * 오른쪽 열 높이는 탭 줄 + 큰 영상 높이라, 오른쪽 열 아래 끝이 큰 영상 아래 끝에 맞는다
 * TODO(팀 확인, #85): 큰 영상 왼쪽 정렬, 오른쪽 열 가변 폭(260~480px), 출동 여부를 큰 영상 아래 끝에 맞춤
 */
export const selectedBodyStyle = {
  '--video-w': 'min(calc(100cqw - clamp(260px, 20vw, 340px) - 12px), calc((100cqh - 48px) * 16 / 9))',
} as CSSProperties
export const selectedBodyClass = 'flex size-full items-start gap-3 [container-type:size]'
export const selectedVideoColumnStyle = { width: 'var(--video-w)' } as CSSProperties
export const selectedAsideStyle = { height: 'calc(48px + var(--video-w) * 9 / 16)' } as CSSProperties
export const selectedAsideClass = 'flex min-w-[260px] max-w-[480px] flex-1 flex-col border-l border-line pl-3'

/**
 * 탭 줄과 16:9 영상을 같은 폭의 기둥에 넣는다. 폭은 영역 폭과 (영역 높이 − 탭 줄 36 − 간격 12) × 16/9 중 작은 값
 * 그래서 탭 줄 오른쪽 글자가 늘 영상 오른쪽 끝에 맞는다 (cqw·cqh는 감싼 영역 기준)
 */
export const videoColumnInnerStyle = { width: 'min(100cqw, calc((100cqh - 48px) * 16 / 9))' } as CSSProperties
