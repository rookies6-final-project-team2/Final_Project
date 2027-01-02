import json
import os
import re
from pathlib import Path
from time import perf_counter_ns

from ultralytics import YOLO
import numpy as np
from ultralytics.trackers.byte_tracker import BYTETracker
from ultralytics.utils import YAML,IterableSimpleNamespace
from ultralytics.utils.checks import check_yaml
try:
    from app.box_filter import nested_keep_indices
except ImportError:  # 컨테이너에서는 /app 이 작업 폴더
    from box_filter import nested_keep_indices


def get_detection_conf(camera_id: str) -> float:
    """카메라별 탐지 임계값을 우선하고, 미설정 시 공통값(기본 0.10)을 사용한다."""
    try:
        default = float(os.getenv("DETECTION_CONF", "").strip() or "0.10")
    except ValueError as exc:
        raise ValueError("DETECTION_CONF는 숫자여야 합니다.") from exc
    if not 0 <= default <= 1:
        raise ValueError("DETECTION_CONF는 0~1 범위여야 합니다.")

    try:
        overrides = json.loads(os.getenv("DETECTION_CONF_OVERRIDES", "").strip() or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError(f"DETECTION_CONF_OVERRIDES JSON 형식 오류: {exc}") from exc
    if not isinstance(overrides, dict):
        raise ValueError("DETECTION_CONF_OVERRIDES는 카메라별 값을 담은 JSON 객체여야 합니다.")
    for key, value in overrides.items():
        if not re.fullmatch(r"[a-z0-9-]+", key):
            raise ValueError(f"DETECTION_CONF_OVERRIDES 카메라 ID 형식 오류: {key!r}")
        if type(value) not in (int, float) or not 0 <= value <= 1:
            raise ValueError(f"DETECTION_CONF_OVERRIDES[{key}]는 0~1 범위의 숫자여야 합니다.")
    return float(overrides.get(camera_id, default))


# 카메라 한 대의 프레임을 받아 규칙 모듈에 전달할 FrameInput을 만든다.
class DetectionAdapter:
    MODEL_ID="yolo26s-person-fall-v7"  # 1/2 시연 모델 변경(v4 → v7 person · fall 2클래스, model/README.md)
    IMGSZ=960
    TRACKER="bytetrack.yaml"
    
    def __init__(self, camera_id):
        # 카메라별 초기화. 탐지 모델을 로드하고 ByteTrack 설정을 읽어 연속 프레임에서 사용할 추적기를 준비한다.
        self.camera_id=camera_id
        self.conf = get_detection_conf(camera_id)
        self.last_infer_ms=None
        # 어댑터를 만들 때 가중치를 한 번 로드하고, 이후 각 프레임의 추론에서 같은 모델을 쓴다.
        model_path=Path(os.environ["MODEL_PATH"])
        self.model=YOLO(model_path)
        tracker_path=check_yaml(self.TRACKER)
        # frame_rate 기본값 30을 유지한다. track_buffer=30이면 15fps 입력에서 유실 트랙을
        # 약 2초간 보관하므로 규칙 모듈의 track_lost_ms(1.5초)보다 길다.
        tracker_config=IterableSimpleNamespace(**YAML.load(tracker_path))
        # 같은 카메라의 다음 프레임에서도 이 추적기를 사용해 이전 위치와 ID를 이어 간다.
        self.tracker=BYTETracker(args=tracker_config)
        
    def _prepare_frame(self, frame):
        # 입력 영상을 검증하고, 원본 해상도를 유지한 3채널 uint8 배열을 탐지 단계에 반환한다.
        # 입력 형식이 잘못되면 예외를 호출자에게 전달한다. 이 프레임으로는 추적기를 갱신하지 않는다.
        if not isinstance(frame, np.ndarray):
            raise ValueError(f"NumPy 배열이 필요합니다: {type(frame).__name__}")
        if frame.dtype!=np.uint8 or frame.size==0:
            raise ValueError(f"비어 있지 않은 uint8 프레임이 필요합니다: dtype={frame.dtype}, shape={frame.shape}")
        # RTSP의 3채널 BGR은 그대로 사용하고, 단일 채널 IR은 밝기 값을 세 채널에 복제한다.
        if frame.ndim==2:
            # (H, W)에 채널 축을 추가하면 아래의 단일 채널 분기에서 (H, W, 1) 입력과 함께 처리된다.
            frame=frame[..., None]
        if frame.ndim==3 and frame.shape[2]==3:
            return frame
        if frame.ndim==3 and frame.shape[2]==1:
            return np.repeat(frame,3,axis=2)
        raise ValueError(f"지원하지 않는 프레임 형태: {frame.shape}")
    
    def _normalize_bbox(self, bbox, width, height):
        # 사람 한 명의 픽셀 박스를 원본 영상 크기에 맞춰 0~1 좌표 [x1, y1, x2, y2]로 변환한다.
        if width<=0 or height<=0:
            raise ValueError("원본 영상의 너비와 높이는 0보다 커야 합니다")
        
        if not np.isfinite(bbox).all():
            raise ValueError("bbox 좌표에 NaN 또는 무한대가 포함되어 있습니다.")

        # 원본 픽셀 좌표를 화면 경계로 제한한 뒤 x는 원본 너비, y는 원본 높이로 나눈다.
        x1,y1,x2,y2=bbox
        x1=min(max(x1,0),width)
        y1=min(max(y1,0),height)
        x2=min(max(x2,0),width)
        y2=min(max(y2,0),height)
        # 경계를 보정한 후에도 너비와 높이가 양수인 박스만 정규화할 수 있다.
        if x1>=x2 or y1>=y2:
            raise ValueError(f"보정 후 유효하지 않은 bbox: {(x1, y1, x2, y2)}")
        
        bbox = [round(v, 4) for v in (x1 / width, y1 / height, x2 / width, y2 / height)]
        return bbox
        
    def _detect_and_track(self,frame):
        started_ns=perf_counter_ns()
        # 프레임 한 장에서 사람을 검출하고 이전 추적 기록과 연결해 사람별 픽셀 박스, 신뢰도, 추적 ID를 반환한다.
        results = self.model.predict(source=frame, imgsz=self.IMGSZ, conf=self.conf, verbose=False)
        # 한 프레임을 입력했으므로 results[0].boxes에 이번 프레임에서 탐지한 모든 사람의 박스가 있다.
        boxes=results[0].boxes
        # 모델 클래스 이름(v7: person · fall). 1클래스 모델(v4 이전)은 모두 person이다.
        classes=[self.model.names[int(c)] for c in boxes.cls.tolist()]
        # 같은 사람 위에 겹쳐 잡힌 좁은 박스를 추적기에 넣기 전에 버린다(box_filter.py).
        # 남기지 않으면 짧은 트랙이 되어 이벤트를 따로 만들고 메인 트랙 ID를 가져가기도 한다.
        # 한 사람 위의 person · fall 박스는 fall을 남긴다(쓰러짐 판정이 fall 클래스를 보므로).
        if len(boxes)>1:
            keep=nested_keep_indices(boxes.xyxy.tolist(), boxes.conf.tolist(),
                                     priority=[1 if c=="fall" else 0 for c in classes])
            if len(keep)<len(boxes):
                boxes=boxes[keep]
                classes=[classes[i] for i in keep]
        # 검출 순서를 유지한다. 아직 추적 ID가 없는 사람도 목록에 남긴다.
        detections=[]
        # 같은 순번의 픽셀 좌표와 신뢰도, 클래스를 한 사람의 검출로 묶는다.
        for bbox, conf, cls_name in zip(boxes.xyxy.tolist(), boxes.conf.tolist(), classes):
            detections.append({"bbox":bbox, "conf": conf, "track_id":None, "class": cls_name})
        boxes=boxes.cpu().numpy()
        # 검출이 0건이어도 프레임당 한 번 갱신해 사람이 보이지 않은 프레임도 추적에 반영한다.
        tracks=self.tracker.update(boxes, frame)
        for track in tracks:
            # 마지막 값은 이번 프레임의 검출 순번이고, 다섯 번째 값은 프레임 간에 유지되는 추적 ID다.
            detection_index=int(track[-1])
            track_id=int(track[4])
            # 원래 검출의 ID만 채워서 YOLO가 반환한 좌표와 신뢰도를 보존한다.
            detections[detection_index]["track_id"]=track_id
            
        self.last_infer_ms=round((perf_counter_ns()-started_ns)/1_000_000,1)
        return detections
    
    def _build_objects(self, detections, width, height):
        # 검출 목록을 순회하며 유효한 박스를 정규화해 FrameInput의 objects 목록을 만든다.
        if width<=0 or height<=0:
            raise ValueError("원본 영상의 너비와 높이는 0보다 커야합니다.")
        objects=[]
        for detection in detections:
            try:
                normalize_bbox=self._normalize_bbox(detection['bbox'],width,height)
            # 화면 밖으로 벗어나 면적이 사라지는 등 좌표가 유효하지 않은 검출만 제외한다.
            except ValueError:
                continue
            # 규칙 모듈에 전달할 사람 객체에는 정규화 좌표와 클래스(person · fall), 신뢰도, 추적 ID를 담는다.
            person={"conf": round(detection["conf"], 3), "track_id":detection['track_id'],
                    "class": detection.get("class", "person"), "bbox": normalize_bbox}
                        
            objects.append(person)
        return objects
    
    def process_frame(self,frame, frame_seq, ts, ts_source):
        # 엔진이 프레임마다 호출한다. 입력 검사, 탐지·추적, 객체 변환을 거쳐 프레임 번호와 시각을 담은 FrameInput을 반환한다.
        frame=self._prepare_frame(frame)
        # NumPy 배열은 (높이, 너비, 채널) 순서이고, 객체 변환 함수에는 너비, 높이 순서로 넘긴다.
        height,width=frame.shape[:2]
        detections=self._detect_and_track(frame)
        objects=self._build_objects(detections,width,height)
        # 빈 장면도 objects가 빈 목록인 FrameInput으로 반환해 규칙 모듈에 프레임 시각을 전달한다.
        frame_input={"frame_seq":frame_seq,"ts":ts,"ts_source":ts_source,"width":width,"height":height,"objects":objects}
        return frame_input
