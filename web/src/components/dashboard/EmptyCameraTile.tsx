// 빈 카메라 칸: 카메라가 4대보다 적을 때 남는 칸 (2×2 고정, lib/cameraSlots.ts)
// 영상 타일(CameraTile)과 같은 16:9 칸·테두리를 쓴다
function EmptyCameraTile() {
  return (
    <div className="flex aspect-video items-center justify-center rounded-lg border border-line2 bg-raised text-sm text-faint">
      연결된 카메라 없음
    </div>
  )
}

export default EmptyCameraTile
