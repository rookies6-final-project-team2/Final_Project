"""선택 사항인 W-03 샘플 영상과 수동 키프레임. 영상·좌표 원본은 저장소 밖에 둔다."""

import json
import subprocess
from itertools import pairwise
from pathlib import Path

FPS = 12
FRAME_COUNT = 288
# track_id → (person_tracks 인덱스, roi-store 진입 프레임, 최초 이탈 프레임)
TRACKS = {7: (2, 198, 232), 8: (1, 202, 223)}


def frame_ms(frame: int) -> int:
    return round(frame * 1000 / FPS)


def bbox_at(keyframes, frame):
    """수동 지정한 두 키프레임 사이를 원본과 같은 방식으로 선형 보간한다."""
    for (first, *a), (last, *b) in pairwise(keyframes):
        if first <= frame <= last:
            fraction = (frame - first) / (last - first)
            return [x + (y - x) * fraction for x, y in zip(a, b, strict=True)]
    return None


def load_snapshots(directory: Path, min_ms: int):
    """서버 시작 시에만 침입 시작 프레임 2장을 추출한다. 외부 파일 경로는 요청으로 받지 않는다."""
    from imageio_ffmpeg import get_ffmpeg_exe

    video = directory / "dataset-test.mp4"
    labels = json.loads((directory / "dataset-bbox-keyframes.json").read_text(encoding="utf-8"))
    if (labels["source_video"], labels["fps"], labels["frame_count"], labels["coordinate_format"]) != (
        video.name,
        FPS,
        FRAME_COUNT,
        "normalized_xyxy",
    ):
        raise ValueError("W-03 샘플 영상과 키프레임 형식을 확인하세요.")

    snapshots = {}
    for track_id, (index, entered, _) in TRACKS.items():
        frame = entered + round(min_ms * FPS / 1000)
        bbox = bbox_at(labels["person_tracks"][index], frame)
        if bbox is None:
            raise ValueError(f"대상 {track_id}의 시작 프레임 좌표가 없습니다.")
        jpeg = subprocess.check_output(
            [
                get_ffmpeg_exe(),
                "-nostdin",
                "-loglevel",
                "error",
                "-i",
                str(video),
                "-vf",
                f"select=eq(n\\,{frame})",
                "-frames:v",
                "1",
                "-f",
                "image2pipe",
                "-c:v",
                "mjpeg",
                "pipe:1",
            ],
            timeout=15,
        )
        if not jpeg:
            raise ValueError(f"샘플 영상에서 {frame}번 프레임을 읽지 못했습니다.")
        snapshots[track_id] = (bbox, jpeg)
    return snapshots
