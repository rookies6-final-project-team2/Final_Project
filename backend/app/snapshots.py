"""근거 프레임(snapshot) 주소와 파일 위치 (API 설계서 E-02 snapshot, L-02 snapshot).

엔진은 이벤트 start 때 SNAPSHOT_DIR/{camera_id}/{event_id}.jpg 를 저장하고 MQTT events.snapshot 에
{"ts", "path": "{camera_id}/{event_id}.jpg"} 를 보낸다. backend 는 이 값을 events.vlm_input.snapshot 에 저장해 두었다가
E-02·L-02 응답에서 url 로 바꿔 준다.

전달 방식(S3 presigned URL 또는 터널로 파일 읽기)이 정해지면 snapshot_url() 과 GET /api/v1/snapshots 만 바꾼다.
지금은 backend 가 같은 볼륨(SNAPSHOT_DIR)을 읽어 직접 내려준다(로컬 compose 기준).
"""

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# {camera_id}/{event_id}.jpg. event_id 는 엔진이 만든 UUID v4 (소문자)
PATH_RE = re.compile(r"^(?P<camera>[a-z0-9-]+)/(?P<file>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.jpg)$")
DEFAULT_BASE_URL = "/api/v1/snapshots"


@dataclass(frozen=True)
class SnapshotSettings:
    """SNAPSHOT_DIR: 엔진과 같은 폴더(비면 파일을 내려주지 않음). SNAPSHOT_BASE_URL: 응답 url 앞부분."""

    directory: Path | None
    base_url: str

    @classmethod
    def from_env(cls) -> "SnapshotSettings":
        directory = os.environ.get("SNAPSHOT_DIR", "").strip()
        base = os.environ.get("SNAPSHOT_BASE_URL", "").strip().rstrip("/") or DEFAULT_BASE_URL
        return cls(Path(directory) if directory else None, base)

    def snapshot_url(self, path: str) -> str:
        return f"{self.base_url}/{path}"

    def file_for(self, camera_id: str, file_name: str) -> Path | None:
        """요청 경로에 해당하는 파일. 형식이 틀리거나 폴더 밖이거나 없으면 None."""
        if self.directory is None or not PATH_RE.fullmatch(f"{camera_id}/{file_name}"):
            return None
        root = self.directory.resolve()
        target = (root / camera_id / file_name).resolve()
        if target.parent.parent != root or not target.is_file():
            return None
        return target


def snapshot_ref(vlm_input: Any) -> dict[str, Any] | None:
    """events.vlm_input 에서 근거 프레임 참조 {"ts", "path"} 를 꺼낸다. 없거나 형식이 틀리면 None."""
    ref = vlm_input.get("snapshot") if isinstance(vlm_input, dict) else None
    if not isinstance(ref, dict):
        return None
    ts, path = ref.get("ts"), ref.get("path")
    if type(ts) is not int or not isinstance(path, str) or not PATH_RE.fullmatch(path):
        return None
    return {"ts": ts, "path": path}


def with_url(snapshot: dict[str, Any] | None, settings: SnapshotSettings) -> dict[str, Any] | None:
    """조회 결과의 snapshot.path 를 응답용 url 로 바꾼다."""
    if snapshot is None:
        return None
    out = {key: value for key, value in snapshot.items() if key != "path"}
    out["url"] = settings.snapshot_url(snapshot["path"])
    return out
