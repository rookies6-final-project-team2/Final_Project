"""선택 사항인 W-03 샘플 영상과 수동 키프레임. 영상·좌표 원본은 저장소 밖에 둔다."""

import json
import subprocess
from itertools import pairwise
from pathlib import Path

FPS = 12
FRAME_COUNT = 288
WIDTH, HEIGHT = 768, 432
# track_id → (person_tracks 인덱스, roi-store 진입 프레임, 최초 이탈 프레임)
TRACKS = {7: (2, 198, 232), 8: (1, 202, 223)}

# 원본이 없는 개발 환경에서만 쓰는 가상 경로. 발 중심이 진입·이탈 프레임에
# roi-store 경계를 넘도록 구성한다. 원본 키프레임은 저장소에 포함하지 않는다.
DEMO_TRACKS = {
    7: [
        [178, 0.58, 0.89, 0.70, 1.0],
        [198, 0.41, 0.35, 0.55, 0.88],
        [210, 0.32, 0.22, 0.44, 0.72],
        [232, 0.08, 0.20, 0.21, 0.60],
        [259, 0.00, 0.46, 0.02, 0.56],
    ],
    8: [
        [178, 0.18, 0.89, 0.28, 1.0],
        [202, 0.22, 0.27, 0.40, 0.88],
        [214, 0.16, 0.20, 0.30, 0.73],
        [223, 0.07, 0.19, 0.22, 0.68],
        [244, 0.00, 0.59, 0.03, 0.65],
    ],
}


def frame_ms(frame: int) -> int:
    return round(frame * 1000 / FPS)


def bbox_at(keyframes, frame):
    """수동 지정한 두 키프레임 사이를 원본과 같은 방식으로 선형 보간한다."""
    for (first, *a), (last, *b) in pairwise(keyframes):
        if first <= frame <= last:
            fraction = (frame - first) / (last - first)
            return [x + (y - x) * fraction for x, y in zip(a, b, strict=True)]
    return None


def load_tracks(directory: Path):
    labels = json.loads((directory / "dataset-bbox-keyframes.json").read_text(encoding="utf-8"))
    expected = {
        "source_video": "dataset-test.mp4",
        "fps": FPS,
        "frame_count": FRAME_COUNT,
        "coordinate_format": "normalized_xyxy",
        "width": WIDTH,
        "height": HEIGHT,
    }
    if any(labels.get(key) != value for key, value in expected.items()):
        raise ValueError("W-03 샘플 영상과 키프레임 형식을 확인하세요.")
    tracks = {}
    for track_id, (index, _, _) in TRACKS.items():
        points = labels["person_tracks"][index]
        previous = -1
        for n, left, top, right, bottom in points:
            if not (
                isinstance(n, int)
                and previous < n < FRAME_COUNT
                and 0 <= left < right <= 1
                and 0 <= top < bottom <= 1
            ):
                raise ValueError(f"대상 {track_id}의 키프레임 순서나 좌표가 잘못되었습니다.")
            previous = n
        tracks[track_id] = points
    return tracks


def detections(detail, tracks, step: int, *, simulate_gap: bool):
    """E-03. 시각 구간은 시작 포함·끝 제외. 녹화 공백과 검출 공백은 별도로 계산한다."""
    clip = detail["clip"]
    start, end = clip["start_at"], clip["end_at"]
    track_id = detail["track_id"]
    result = {"event_id": detail["event_id"], "width": WIDTH, "height": HEIGHT}
    if clip["status"] != "ready" or track_id not in tracks:
        return {**result, "frames": [], "gaps": [{"start_ts": start, "end_ts": end}]}

    _, entered, _ = TRACKS[track_id]
    origin = detail["entered_at"] - frame_ms(entered)
    gaps = []
    if simulate_gap:
        gaps.append({"start_ts": origin + 18_000, "end_ts": origin + 18_500})
    source_end = origin + frame_ms(FRAME_COUNT)
    if source_end < end:
        gaps.append({"start_ts": source_end, "end_ts": end})

    frames = []
    for frame in range(FRAME_COUNT):
        ts = origin + frame_ms(frame)
        if not start <= ts < end or any(g["start_ts"] <= ts < g["end_ts"] for g in gaps):
            continue
        bbox = bbox_at(tracks[track_id], frame)
        frames.append({"ts": ts, "bbox": bbox, "conf": 0.9 if bbox is not None else None})
    return {**result, "frames": frames[::step], "gaps": gaps}


def load_snapshots(directory: Path, min_ms: int, tracks):
    """서버 시작 시에만 침입 시작 프레임 2장을 추출한다. 외부 파일 경로는 요청으로 받지 않는다."""
    from imageio_ffmpeg import get_ffmpeg_exe

    video = directory / "dataset-test.mp4"
    snapshots = {}
    for track_id, (_, entered, _) in TRACKS.items():
        frame = entered + round(min_ms * FPS / 1000)
        bbox = bbox_at(tracks[track_id], frame)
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
