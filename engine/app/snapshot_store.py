"""
근거 프레임(snapshot) 저장 (MQTT 규격서 3.2, DB 설계서 1장)

이벤트 start 때 그 프레임을 SNAPSHOT_DIR/{camera_id}/{event_id}.jpg 로 저장하고
events.snapshot 에 {"ts", "path"} 를 넣는다. SNAPSHOT_DIR 이 비어 있으면 저장하지 않고 snapshot 은 null.
S3 업로드(snapshots/{camera_id}/{event_id}.jpg)는 팀 GPU 서버의 snapshot-uploader 가 이 폴더를 보고 한다(시스템 구성도).

- 파일은 임시 이름으로 쓴 뒤 이름을 바꿔서, 업로더가 쓰는 중인 파일을 읽지 않게 한다.
- 저장에 실패해도 이벤트 발행은 막지 않는다. snapshot 만 null 로 보낸다(규격서 4.3에서 snapshot 이 빠지는 경우와 같음).
"""
import os

try:
    from app.mqtt_messages import snapshot_ref
except ModuleNotFoundError:  # 컨테이너: app/ 내용이 /app 에 바로 복사됨
    from mqtt_messages import snapshot_ref

JPEG_QUALITY = 90


def snapshot_dir(env=None):
    """SNAPSHOT_DIR 환경변수. 비어 있으면 None(저장 안 함)."""
    env = os.environ if env is None else env
    return (env.get("SNAPSHOT_DIR") or "").strip() or None


def _encode_jpeg(bgr):
    import cv2  # ultralytics 가 설치하는 OpenCV. 모듈을 읽을 때는 불러오지 않아 단위 테스트가 가볍다

    ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise ValueError("JPEG 인코딩 실패")
    return buf.tobytes()


class SnapshotStore:
    """근거 프레임을 로컬 폴더에 저장한다. 카메라 작업 스레드에서만 부른다(카메라마다 하위 폴더가 달라 서로 겹치지 않음)."""

    def __init__(self, root, encode=_encode_jpeg):
        self.root = root
        self._encode = encode

    @classmethod
    def from_env(cls, env=None):
        root = snapshot_dir(env)
        return cls(root) if root else None

    def save(self, camera_id, event_id, ts, bgr):
        """저장하고 snapshot 필드를 돌려준다. 실패하면 예외를 그대로 올린다(부른 쪽이 null 로 보냄)."""
        ref = snapshot_ref(camera_id, event_id, ts)
        path = os.path.join(self.root, *ref["path"].split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = self._encode(bgr)
        tmp = f"{path}.tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        return ref
