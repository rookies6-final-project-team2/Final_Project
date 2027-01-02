"""
AI 엔진 진입점 (Dockerfile CMD): RTSP 수신 → 사람 탐지·추적 → ROI 판정 → MQTT 발행

카메라마다 DetectionAdapter · RuleEngine · MqttPublisher 를 하나씩 만들어 CameraPipeline 으로 묶는다(engine/app/pipeline.py).
수신만 확인할 때는 이 파일 대신 rtsp_receiver.py 를 실행한다(모델 불필요).

정상 종료(SIGTERM, docker compose stop) 순서 — MQTT 메시지 규격서 4.2
  GLib 루프 종료 → 수신 파이프라인 정리 → 작업 스레드 정지(처리 중 프레임은 끝냄)
  → 카메라마다 동시에: 진행 중 이벤트 engine_stop end 발행 → offline 발행 → 접속 종료

환경변수 (수신·MQTT 는 rtsp_receiver.py · mqtt_publisher.py 참고)
  MODEL_PATH            가중치 파일(컨테이너 안 경로). 없거나 로드에 실패하면 오류 로그 후 종료 코드 1
  DETECTION_CONF        YOLO 탐지 최소 신뢰도(기본 0.10)
  DETECTION_CONF_OVERRIDES  카메라별 탐지 최소 신뢰도(JSON 객체)
  ROI_CONFIG_PATH       cam1 초기 ROI 파일(규격서 3.4). 비우면 MQTT 설정을 받기 전까지 판정하지 않음
  ROI_CONFIG_PATH_CAM2 ~ _CAM8  cam2~cam8 ROI 설정 파일. 규칙은 위와 같음
  ENGINE_VERSION        status 의 engine_version, 기본 develop
"""
import os
import sys
import threading
from pathlib import Path

try:
    from app import rtsp_receiver
    from app.detection_adapter import DetectionAdapter
    from app.mqtt_publisher import MqttPublisher
    from app.pipeline import CameraPipeline, load_roi_setup, log, roi_config_path
    from app.snapshot_store import SnapshotStore
except ModuleNotFoundError as exc:
    if exc.name not in ("app", "app.rtsp_receiver", "app.detection_adapter", "app.mqtt_publisher", "app.pipeline"):
        raise  # ultralytics · gi 등 의존성이 없는 경우는 그대로 알림
    import rtsp_receiver  # 컨테이너: app/ 내용이 /app 에 바로 복사됨
    from detection_adapter import DetectionAdapter
    from mqtt_publisher import MqttPublisher
    from pipeline import CameraPipeline, load_roi_setup, log, roi_config_path
    from snapshot_store import SnapshotStore


def _load_adapter(cam_id):
    """카메라별 탐지 어댑터(모델 로드). 가중치 파일 문제는 원인이 보이게 먼저 확인한다."""
    model_path = os.getenv("MODEL_PATH", "").strip()
    if not model_path:
        raise RuntimeError("MODEL_PATH 가 비어 있음")
    if not Path(model_path).is_file():
        # compose 에서 MODEL_HOST_PATH 파일이 없으면 docker 가 그 자리에 빈 폴더를 만들어 마운트한다
        raise RuntimeError(f"가중치 파일이 없음: MODEL_PATH={model_path} (.env 의 MODEL_HOST_PATH 확인)")
    return DetectionAdapter(cam_id)


def build_pipelines(engine_version):
    pipelines = {}
    snapshots = SnapshotStore.from_env()
    if snapshots is None:
        print("[info] SNAPSHOT_DIR 없음 → 근거 프레임을 저장하지 않음(events.snapshot null)", flush=True)
    else:
        print(f"[info] 근거 프레임 저장 {snapshots.root}/{{camera_id}}/{{event_id}}.jpg", flush=True)
    for cam_id, _url in rtsp_receiver.camera_sources():
        path = roi_config_path(cam_id)
        roi = load_roi_setup(cam_id, path)
        if roi.error:
            log(cam_id, f"[warn] {roi.error} → 판정 없이 detections · status 만 발행")
        elif roi.rule_engine is None:
            log(cam_id, "[info] ROI 설정 없음 → 판정 없이 detections · status 만 발행")
        else:
            log(cam_id, f"[info] ROI 설정 {path} (config_version {roi.config_version})")
        adapter = _load_adapter(cam_id)
        log(cam_id, f"[info] 모델 로드 {adapter.MODEL_ID} imgsz={adapter.IMGSZ} conf={adapter.conf}")
        pipelines[cam_id] = CameraPipeline(
            cam_id, rtsp_receiver.ENGINE_RUN_ID, adapter, MqttPublisher(cam_id), roi,
            model=adapter.MODEL_ID, engine_version=engine_version, snapshot_store=snapshots,
        )
    return pipelines


def main():
    engine_version = os.getenv("ENGINE_VERSION", "").strip() or "develop"
    try:
        pipelines = build_pipelines(engine_version)
    except Exception as exc:
        print(f"[error] 엔진 시작 실패: {type(exc).__name__}: {exc}", flush=True)
        return 1

    for p in pipelines.values():
        p.publisher.start(on_roi_config=p.submit_roi_config)
        p.start()

    def on_frame(frame):
        pipelines[frame.camera_id].submit(frame)

    def on_tick(receivers, _now):
        for r in receivers:
            state = "online" if r.is_receiving else "reconnecting"
            pipelines[r.cam_id].tick(state, r.last_error)

    try:
        rtsp_receiver.main(on_frame=on_frame, on_tick=on_tick)  # 종료 신호까지
    finally:
        for p in pipelines.values():
            p.stop()
        # 카메라마다 offline 확인을 최대 5초 기다리므로 동시에 닫는다
        closers = [threading.Thread(target=p.close, name=f"close-{p.camera_id}") for p in pipelines.values()]
        for t in closers:
            t.start()
        for t in closers:
            t.join()
    print("[info] 엔진 정상 종료", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
