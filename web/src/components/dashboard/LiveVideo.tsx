import VideoFrame from './VideoFrame.tsx'

// 실시간 탭 (화면설계서 W-01 #13·#14, Figma 디자인 v0.3). 영상 위에는 LIVE 표시만 둔다
// camera_id와 마지막 프레임 시각은 탭 줄 오른쪽에 있다 (EventVideoArea)
// bbox·ROI 점선은 #85 범위 밖
function LiveVideo() {
  return (
    <VideoFrame message="영상 연결 전입니다.">
      {/* TODO(#85): WHEP 실시간 영상(webrtc_url) 연결, object-fit: contain */}
      <span className="absolute top-2 left-2 flex h-[26px] items-center gap-1.5 rounded-full border border-line2 bg-night/75 px-2.5 text-xs font-bold text-ivory backdrop-blur-sm">
        <span aria-hidden className="size-2 rounded-full bg-red" />
        LIVE
      </span>
    </VideoFrame>
  )
}

export default LiveVideo
