"""snapshot_store.py 단위 테스트. OpenCV 없이 가짜 인코더로 파일 저장 규칙만 확인한다."""
import numpy as np

from app.snapshot_store import SnapshotStore, snapshot_dir

EVENT_ID = "3f1c2a9e-6b1d-4c3e-9a51-2d7c0f8e4b11"


def test_snapshot_dir_env():
    assert snapshot_dir({}) is None
    assert snapshot_dir({"SNAPSHOT_DIR": "  "}) is None
    assert snapshot_dir({"SNAPSHOT_DIR": " /snapshots "}) == "/snapshots"
    assert SnapshotStore.from_env({}) is None
    assert SnapshotStore.from_env({"SNAPSHOT_DIR": "/snapshots"}).root == "/snapshots"


def test_save_writes_camera_folder_and_returns_ref(tmp_path):
    store = SnapshotStore(str(tmp_path), encode=lambda bgr: b"jpeg-bytes")
    ref = store.save("cam2", EVENT_ID, 1795445017123, np.zeros((4, 4, 3), np.uint8))
    assert ref == {"ts": 1795445017123, "path": f"cam2/{EVENT_ID}.jpg"}
    saved = tmp_path / "cam2" / f"{EVENT_ID}.jpg"
    assert saved.read_bytes() == b"jpeg-bytes"
    assert list((tmp_path / "cam2").iterdir()) == [saved]  # 임시 파일이 남지 않음


def test_save_encode_failure_leaves_no_file(tmp_path):
    def broken(_bgr):
        raise ValueError("JPEG 인코딩 실패")

    store = SnapshotStore(str(tmp_path), encode=broken)
    try:
        store.save("cam1", EVENT_ID, 1, np.zeros((4, 4, 3), np.uint8))
    except ValueError:
        pass
    assert list((tmp_path / "cam1").iterdir()) == []
