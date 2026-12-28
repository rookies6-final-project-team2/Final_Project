"""
주·야간 통합 운영(모델 1개)과 분리 운영(모델 2개)의 GPU 메모리 · 처리 FPS · 전환 시간 측정 (이슈 #222)

엔진과 같은 DetectionAdapter(imgsz 960, conf 기본 0.10, ByteTrack)로 같은 영상 구간을 처리한다.
엔진처럼 카메라마다 어댑터(모델)를 따로 만들고, 카메라가 여러 대면 카메라마다 스레드 하나로 동시에 돌린다.
시나리오마다 새 프로세스에서 실행해 CUDA 컨텍스트 · 캐시 메모리가 섞이지 않게 한다.

시나리오
  cam1_unified  카메라 1대, 통합 모델 1개
  cam1_split    카메라 1대, 분리 모델 2개 (둘 다 GPU에 상주, 프레임은 현재 시간대 모델 1개로만 처리)
  cam4_unified  카메라 4대, 모델 4개 (현재 엔진 구조)
  cam4_split    카메라 4대, 모델 8개
  swap          분리 운영에서 주·야간 전환 시간 (상주 전환 / 내리고 새로 올리는 교체)

분리 운영의 주간 모델 자리는 야간 모델(--split)을 한 번 더 올려 대신한다(구조가 같아 자원도 같음).

메모리 기준
  - nvidia-smi: 이 프로세스의 used_memory(찾을 수 있을 때). 컨테이너 안이라 PID가 안 보이면
    측정 GPU의 memory.used 증가분(프로세스 시작 전 대비)으로 대신한다. 이때는 같은 GPU의 다른
    프로세스(vLLM 등) 메모리가 측정 중에 변하지 않아야 한다. 결과의 mem_method 에 어느 쪽인지 남긴다.
  - torch.cuda.max_memory_allocated() / memory_reserved(): 함께 기록

실행 (GPU 서버, 엔진 이미지 안에서. 명령은 이슈 댓글 초안 참고)
  python3 measure_model_resources.py --unified v4.pt --split v2.pt --video demo_cam1.mp4 --out result.json
  한 시나리오만: --only cam1_unified,swap
결과: --out JSON(시나리오별 원본 값) + 표준 출력에 마크다운 표. 가중치 · 영상 · 결과 JSON은 커밋하지 않는다.
"""
import argparse
import gc
import json
import os
import platform
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

# 저장소(engine/tools/)에서 실행하면 engine/ 을, 엔진 이미지 안에서 실행하면 /app 을 import 경로에 넣는다.
ENGINE_DIR = Path(__file__).resolve().parents[1]
for p in (str(ENGINE_DIR), "/app"):
    if p not in sys.path:
        sys.path.insert(0, p)

SCENARIOS = {
    # 이름: (카메라 수, 카메라당 모델 수)
    "cam1_unified": (1, 1),
    "cam1_split": (1, 2),
    "cam4_unified": (4, 1),
    "cam4_split": (4, 2),
}
ORDER = ["cam1_unified", "cam1_split", "cam4_unified", "cam4_split", "swap"]


# ---------------------------------------------------------------- nvidia-smi
def _smi(args):
    try:
        out = subprocess.run(["nvidia-smi", *args, "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if out.returncode != 0:
        return []
    return [[c.strip() for c in line.split(",")] for line in out.stdout.strip().splitlines() if line.strip()]


def smi_gpus():
    """{uuid: {"name", "used", "total"}} (MiB)"""
    gpus = {}
    for row in _smi(["--query-gpu=uuid,name,memory.used,memory.total"]):
        if len(row) == 4:
            gpus[row[0]] = {"name": row[1], "used": int(row[2]), "total": int(row[3])}
    return gpus


def smi_proc_mem(pid, gpu_uuid):
    """이 PID가 해당 GPU에서 쓰는 메모리(MiB). 보이지 않으면 None"""
    for row in _smi(["--query-compute-apps=pid,gpu_uuid,used_memory"]):
        if len(row) == 3 and row[0] == str(pid) and (gpu_uuid is None or row[1] == gpu_uuid):
            try:
                return int(row[2])
            except ValueError:
                return None
    return None


def torch_gpu_uuid(torch, baseline):
    """torch cuda:0 에 해당하는 nvidia-smi UUID. 못 찾으면 GPU가 하나일 때 그것을 쓴다."""
    try:
        u = str(torch.cuda.get_device_properties(0).uuid)
        u = u if u.startswith("GPU-") else f"GPU-{u}"
        if u in baseline:
            return u
    except Exception:
        pass
    if len(baseline) == 1:
        return next(iter(baseline))
    name = torch.cuda.get_device_name(0)
    same = [k for k, v in baseline.items() if v["name"] == name]
    return same[0] if len(same) == 1 else None


def mem_snapshot(torch, baseline, gpu_uuid):
    torch.cuda.synchronize()
    now = smi_gpus()
    proc = smi_proc_mem(os.getpid(), gpu_uuid)
    delta = None
    if gpu_uuid and gpu_uuid in now and gpu_uuid in baseline:
        delta = now[gpu_uuid]["used"] - baseline[gpu_uuid]["used"]
    return {
        "smi_proc_mib": proc,
        "smi_delta_mib": delta,
        "smi_mib": proc if proc is not None else delta,
        "mem_method": "process" if proc is not None else "device_delta",
        "torch_max_alloc_mib": round(torch.cuda.max_memory_allocated() / 2**20, 1),
        "torch_reserved_mib": round(torch.cuda.memory_reserved() / 2**20, 1),
    }


# ---------------------------------------------------------------- 공통
def load_frames(video, start_sec, n):
    import cv2
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        sys.exit(f"영상을 열 수 없음: {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 0
    if start_sec > 0:
        cap.set(cv2.CAP_PROP_POS_MSEC, start_sec * 1000)
    frames = []
    while len(frames) < n:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    cap.release()
    if not frames:
        sys.exit("프레임을 읽지 못함")
    h, w = frames[0].shape[:2]
    return frames, {"video": Path(video).name, "video_fps": round(fps, 2), "width": w, "height": h,
                    "start_sec": start_sec, "frames": len(frames)}


def import_adapter():
    try:
        from app.detection_adapter import DetectionAdapter  # 저장소
    except ModuleNotFoundError as exc:
        if exc.name not in ("app", "app.detection_adapter"):
            raise
        from detection_adapter import DetectionAdapter  # 엔진 이미지: app/ 내용이 /app 에 바로 있음
    return DetectionAdapter


def make_adapter(DetectionAdapter, weight, cam_id):
    os.environ["MODEL_PATH"] = str(weight)  # DetectionAdapter 가 생성 시 MODEL_PATH 를 읽음
    return DetectionAdapter(cam_id)


def warmup(adapter, frames, n):
    for i in range(n):
        adapter.process_frame(frames[i % len(frames)], i, 0, "pts")


def pctl(values, q):
    s = sorted(values)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def env_info(torch):
    import ultralytics
    return {
        "gpu": torch.cuda.get_device_name(0),
        "torch": torch.__version__,
        "cuda": torch.version.cuda,
        "ultralytics": ultralytics.__version__,
        "python": platform.python_version(),
    }


# ---------------------------------------------------------------- 시나리오 실행 (자식 프로세스)
def run_load_scenario(name, args):
    baseline = smi_gpus()  # CUDA 초기화 전
    import torch
    DetectionAdapter = import_adapter()

    if not torch.cuda.is_available():
        sys.exit("CUDA를 쓸 수 없음 (컨테이너에 GPU가 붙었는지 확인)")
    gpu_uuid = torch_gpu_uuid(torch, baseline)
    frames, vinfo = load_frames(args.video, args.start_sec, args.frames)
    cams, per_cam = SCENARIOS[name]
    weights = [args.unified] if per_cam == 1 else [args.split, args.split]

    # 카메라마다 모델을 따로 로드(엔진 구조). 분리 운영은 비활성 모델도 워밍업해 GPU에 올려 둔다.
    adapters = []
    t0 = time.perf_counter()
    for c in range(cams):
        cam = [make_adapter(DetectionAdapter, w, f"cam{c + 1}") for w in weights]
        for a in cam:
            warmup(a, frames, args.warmup)
        adapters.append(cam)
    load_s = time.perf_counter() - t0
    mem_loaded = mem_snapshot(torch, baseline, gpu_uuid)
    torch.cuda.reset_peak_memory_stats()

    # 처리: 카메라마다 스레드 하나, 현재 시간대 모델(0번) 하나로 모든 프레임 처리
    results = [None] * cams
    barrier = threading.Barrier(cams)

    def worker(ci):
        a = adapters[ci][0]
        infer = []
        barrier.wait()
        s = time.perf_counter()
        for i, f in enumerate(frames):
            a.process_frame(f, i, 0, "pts")
            infer.append(a.last_infer_ms)
        torch.cuda.synchronize()
        results[ci] = (time.perf_counter() - s, infer)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(cams)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    mem_run = mem_snapshot(torch, baseline, gpu_uuid)

    cam_fps = [round(len(frames) / el, 1) for el, _ in results]
    infer_all = [v for _, inf in results for v in inf]
    out = {
        "scenario": name, "cameras": cams, "models_loaded": cams * per_cam,
        "conf_by_camera": {cam[0].camera_id: cam[0].conf for cam in adapters},
        "weights": [Path(w).name for w in weights],
        "load_and_warmup_s": round(load_s, 2),
        "mem_after_load": mem_loaded,
        "mem_after_run": mem_run,
        "fps_per_cam": cam_fps,
        "fps_per_cam_mean": round(statistics.mean(cam_fps), 1),
        "fps_total": round(sum(cam_fps), 1),
        "infer_ms_mean": round(statistics.mean(infer_all), 1),
        "infer_ms_p95": round(pctl(infer_all, 0.95), 1),
        "gpu_total_mib": baseline.get(gpu_uuid, {}).get("total"),
        "gpu_used_before_mib": baseline.get(gpu_uuid, {}).get("used"),
        "video": vinfo, "env": env_info(torch),
    }
    if args.hold > 0:
        print(f"[hold] PID {os.getpid()} — {args.hold}초 대기. 호스트에서 nvidia-smi 로 확인", file=sys.stderr, flush=True)
        time.sleep(args.hold)
    return out


def run_swap(args):
    baseline = smi_gpus()
    import torch
    DetectionAdapter = import_adapter()

    if not torch.cuda.is_available():
        sys.exit("CUDA를 쓸 수 없음 (컨테이너에 GPU가 붙었는지 확인)")
    gpu_uuid = torch_gpu_uuid(torch, baseline)
    frames, vinfo = load_frames(args.video, args.start_sec, max(60, args.warmup * 2))

    def timed(a, i):
        s = time.perf_counter()
        a.process_frame(frames[i % len(frames)], i, 0, "pts")
        torch.cuda.synchronize()
        return (time.perf_counter() - s) * 1000

    # (1) 상주 전환: 두 모델이 모두 GPU에 있을 때 다른 모델로 바꾼 첫 프레임 처리 시간
    day = make_adapter(DetectionAdapter, args.split, "cam1")
    night = make_adapter(DetectionAdapter, args.split, "cam1")
    warmup(day, frames, args.warmup)
    warmup(night, frames, args.warmup)
    resident = []
    for r in range(args.repeats):
        cur, nxt = (day, night) if r % 2 == 0 else (night, day)
        steady = [timed(cur, i) for i in range(20)]
        resident.append({"steady_ms": round(statistics.median(steady), 1),
                         "first_after_switch_ms": round(timed(nxt, 0), 1)})
    del day, night
    gc.collect()
    torch.cuda.empty_cache()

    # (2) 교체: 현재 모델을 내리고(GPU 메모리 해제) 다른 모델을 파일에서 새로 로드해 첫 프레임을 처리할 때까지
    cur = make_adapter(DetectionAdapter, args.split, "cam1")
    warmup(cur, frames, args.warmup)
    reload = []
    for r in range(args.repeats):
        steady = [timed(cur, i) for i in range(20)]
        t0 = time.perf_counter()
        del cur
        gc.collect()
        torch.cuda.empty_cache()
        torch.cuda.synchronize()
        t1 = time.perf_counter()
        cur = make_adapter(DetectionAdapter, args.split, "cam1")  # 가중치 파일 로드(CPU) + 추적기 준비
        t2 = time.perf_counter()
        first = timed(cur, 0)  # 첫 추론에서 GPU로 옮김 · fuse
        t3 = time.perf_counter()
        second = timed(cur, 1)
        reload.append({
            "steady_ms": round(statistics.median(steady), 1),
            "unload_ms": round((t1 - t0) * 1000, 1),
            "load_ms": round((t2 - t1) * 1000, 1),
            "first_frame_ms": round(first, 1),
            "second_frame_ms": round(second, 1),
            "total_ms": round((t3 - t0) * 1000, 1),
        })
        warmup(cur, frames, args.warmup)

    def med(rows, k):
        return round(statistics.median(r[k] for r in rows), 1)

    return {
        "scenario": "swap", "repeats": args.repeats, "weights": [Path(args.split).name],
        "conf_by_camera": {cur.camera_id: cur.conf},
        "resident": resident, "reload": reload,
        "resident_first_after_switch_ms_median": med(resident, "first_after_switch_ms"),
        "resident_steady_ms_median": med(resident, "steady_ms"),
        "reload_total_ms_median": med(reload, "total_ms"),
        "reload_total_ms_max": round(max(r["total_ms"] for r in reload), 1),
        "reload_load_ms_median": med(reload, "load_ms"),
        "reload_first_frame_ms_median": med(reload, "first_frame_ms"),
        "reload_steady_ms_median": med(reload, "steady_ms"),
        "gpu_uuid_found": gpu_uuid is not None,
        "video": vinfo, "env": env_info(torch),
    }


# ---------------------------------------------------------------- 부모: 시나리오별 자식 프로세스 실행 · 표 출력
def report(results, args):
    lines = []
    env = next((r["env"] for r in results if "env" in r), {})
    vid = next((r["video"] for r in results if "video" in r), {})
    lines.append(f"- 장비: {env.get('gpu')} · torch {env.get('torch')} (CUDA {env.get('cuda')}) · ultralytics {env.get('ultralytics')}")
    lines.append(f"- 입력: {vid.get('video')} {vid.get('width')}x{vid.get('height')}, {vid.get('start_sec')}초부터 "
                 f"{args.frames}프레임, imgsz 960, 워밍업 {args.warmup}프레임")
    for r in results:
        if r.get("conf_by_camera"):
            values = ", ".join(f"{cam}={conf}" for cam, conf in r["conf_by_camera"].items())
            lines.append(f"- {r['scenario']} 탐지 conf: {values}")
    lines.append(f"- 통합: {Path(args.unified).name} / 분리: {Path(args.split).name} ×2 (주간 자리 대신)")
    lines.append("")
    lines.append("| 구성 | 카메라 | 모델 수 | GPU 메모리 nvidia-smi (MiB) | torch 최대 할당 (MiB) | 카메라당 FPS | 합계 FPS | 추론 ms 평균 / p95 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    label = {"cam1_unified": "통합", "cam1_split": "분리", "cam4_unified": "통합", "cam4_split": "분리"}
    methods = set()
    for r in results:
        if r.get("scenario") not in SCENARIOS:
            continue
        m = r["mem_after_run"]
        methods.add(m["mem_method"])
        lines.append(f"| {label[r['scenario']]} | {r['cameras']} | {r['models_loaded']} | {m['smi_mib']} | "
                     f"{m['torch_max_alloc_mib']} | {r['fps_per_cam_mean']} | {r['fps_total']} | "
                     f"{r['infer_ms_mean']} / {r['infer_ms_p95']} |")
    if methods:
        lines.append("")
        lines.append("nvidia-smi 메모리 기준: " + ", ".join(
            {"process": "프로세스별 used_memory", "device_delta": "GPU memory.used 증가분(측정 전 대비)"}[x] for x in sorted(methods)))
    sw = next((r for r in results if r.get("scenario") == "swap"), None)
    if sw:
        lines.append("")
        lines.append(f"| 주·야간 전환 (분리 운영, {sw['repeats']}회 중앙값) | 시간 (ms) |")
        lines.append("|---|---|")
        lines.append(f"| 두 모델 상주: 전환 후 첫 프레임 처리 (평소 {sw['resident_steady_ms_median']}) | {sw['resident_first_after_switch_ms_median']} |")
        lines.append(f"| 교체: 내리기 → 파일 로드 → 첫 프레임 처리 완료 (최대 {sw['reload_total_ms_max']}) | {sw['reload_total_ms_median']} |")
        lines.append(f"| └ 그중 가중치 로드 / 첫 프레임 (평소 {sw['reload_steady_ms_median']}) | {sw['reload_load_ms_median']} / {sw['reload_first_frame_ms_median']} |")
    for r in results:
        if "error" in r:
            lines.append(f"\n[실패] {r['scenario']}: {r['error']}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--unified", required=True, help="통합 모델 가중치 (yolo26s-person-v4.pt)")
    ap.add_argument("--split", required=True, help="분리 운영 모델 가중치 (yolo26s-person-v2.pt, 주간 자리도 이것으로 대신)")
    ap.add_argument("--video", required=True, help="측정 영상 (모든 시나리오가 같은 구간 사용)")
    ap.add_argument("--start-sec", type=float, default=0.0)
    ap.add_argument("--frames", type=int, default=300, help="측정 프레임 수 (기본 300 = 15fps 20초)")
    ap.add_argument("--warmup", type=int, default=10, help="모델마다 워밍업 프레임 수")
    ap.add_argument("--repeats", type=int, default=5, help="전환 시간 반복 횟수")
    ap.add_argument("--only", default="", help="쉼표로 시나리오 지정 (기본 전부): " + ",".join(ORDER))
    ap.add_argument("--out", default="model_resources.json")
    ap.add_argument("--hold", type=int, default=0, help="측정 후 N초 대기(호스트 nvidia-smi 로 직접 확인할 때)")
    ap.add_argument("--child", default="", help=argparse.SUPPRESS)
    args = ap.parse_args()

    if args.child:  # 자식: 시나리오 하나를 실행하고 JSON 한 줄 출력
        r = run_swap(args) if args.child == "swap" else run_load_scenario(args.child, args)
        print("@@RESULT@@" + json.dumps(r, ensure_ascii=False), flush=True)
        return 0

    for p in (args.unified, args.split, args.video):
        if not Path(p).is_file():
            sys.exit(f"파일 없음: {p}")
    names = [n.strip() for n in args.only.split(",") if n.strip()] or ORDER
    bad = [n for n in names if n not in ORDER]
    if bad:
        sys.exit(f"모르는 시나리오: {bad}")

    results = []
    base = sys.argv[1:]
    for n in names:
        print(f"[run] {n} …", file=sys.stderr, flush=True)
        proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), *base, "--child", n],
                              stdout=subprocess.PIPE, text=True)  # 자식의 로그(stderr)는 화면에 그대로
        line = next((l for l in proc.stdout.splitlines() if l.startswith("@@RESULT@@")), None)
        if proc.returncode != 0 or line is None:
            results.append({"scenario": n, "error": f"종료 코드 {proc.returncode}, 위 오류 로그 참고"})
            print(f"[fail] {n}", file=sys.stderr, flush=True)
            continue
        r = json.loads(line[len("@@RESULT@@"):])
        results.append(r)
        print(f"[done] {n}", file=sys.stderr, flush=True)
        time.sleep(3)  # 이전 프로세스의 GPU 메모리가 반환될 시간

    Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(report(results, args))
    print(f"\n원본 값: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
