"""
쓰러짐 규칙(3.30) 영상 확인 도구 (PC 전용, ultralytics·opencv 필요)

영상 파일을 프레임마다 DetectionAdapter(탐지·추적)에 넣고, 그 FrameInput을 RuleEngine에 넣어
쓰러짐 이벤트와 프레임별 클래스(person · fall)·bbox 비율을 기록한다. 결과는 engine/validation/ 에 정리할 때 쓴다.
1/2부터 쓰러짐 판정은 fall 클래스로 한다. 비율은 이전 규칙(가로/세로 >= 1.2)과 비교하는 참고값이다.

실행 (Git Bash, engine/ 폴더에서):
    export MODEL_PATH="/c/path/to/yolo26s-person-fall-v7.pt"
    py -3.12 tools/fall_video_check.py --video "/d/fall/01.mp4" --out-dir "$HOME/fall_check" --lying 12.0-25.5

- 영상 경로는 인자로, 가중치는 MODEL_PATH 환경변수로 받는다(경로를 코드에 고정하지 않음).
- ts = 영상 시작 0ms 기준 프레임 시각(frame_index × 1000 / fps). 시계를 쓰지 않는다.
- --lying: 사람이 실제로 누워 있는 구간(초, 여러 개는 쉼표). 주면 누운·서 있는 구간별 비율 분포와
  start 지연(누운 시각 → start), 누운 구간 안에서 비율이 기준 아래로 흔들린 횟수를 요약한다.
- 출력: {영상이름}_events.jsonl(쓰러짐 이벤트), {영상이름}_ratios.csv(프레임·객체별 비율),
  {영상이름}_summary.md(요약). --annotate 를 주면 bbox·비율을 그린 mp4도 만든다.
  영상·가중치·출력 파일은 커밋하지 않는다.
"""
import argparse
import csv
import json
import os
import statistics
import sys
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE_DIR))

from app.rules import RuleEngine  # noqa: E402
from app.rules.fall import FallRule  # noqa: E402

DEFAULT_CONFIG = ENGINE_DIR.parent / "docs" / "interface" / "samples" / "roi_cam1.json"
# 이전 쓰러짐 규칙의 비율 기준(1/2 제거, 참고값으로만 씀)과 가장자리 여유(정규화 좌표)
RATIO_REF = 1.2
EDGE_MARGIN = 0.01


def pixel_aspect_ratio(bbox, width, height):
    """정규화 bbox의 픽셀 기준 가로/세로 비율. 계산할 수 없으면 None."""
    if not width or not height or width <= 0 or height <= 0:
        return None
    x1, y1, x2, y2 = bbox
    height_px = (y2 - y1) * height
    return (x2 - x1) * width / height_px if height_px > 0 else None


def parse_args():
    """명령행 인자."""
    p = argparse.ArgumentParser(description="쓰러짐 규칙 영상 확인 (PC 전용)")
    p.add_argument("--video", required=True, help="영상 파일 경로")
    p.add_argument("--out-dir", required=True, help="결과를 쓸 폴더 (커밋하지 않음)")
    p.add_argument("--config", default=str(DEFAULT_CONFIG), help="ROI 설정 JSON (기본: samples/roi_cam1.json)")
    p.add_argument("--camera-id", default="cam1")
    p.add_argument("--lying", default="", help="실제로 누워 있는 구간(초). 예: 12.0-25.5,40-52")
    p.add_argument("--target-fps", type=float, default=None, help="이 fps로 프레임을 건너뛰어 처리 (기본: 영상 fps 그대로)")
    p.add_argument("--annotate", action="store_true", help="bbox·비율을 그린 mp4를 함께 저장")
    return p.parse_args()


def parse_intervals(text):
    """'12-25.5,40-52' → [(12000, 25500), (40000, 52000)] (ms)."""
    intervals = []
    for part in filter(None, (x.strip() for x in text.split(","))):
        start, end = part.split("-")
        intervals.append((round(float(start) * 1000), round(float(end) * 1000)))
    return intervals


def in_intervals(ms, intervals):
    """ms가 구간 중 하나에 들어가는지."""
    return any(start <= ms <= end for start, end in intervals)


def touches_edge(bbox):
    """bbox가 화면 가장자리에 닿았는지 (잘린 bbox 의심)."""
    x1, y1, x2, y2 = bbox
    return x1 <= EDGE_MARGIN or y1 <= EDGE_MARGIN or x2 >= 1 - EDGE_MARGIN or y2 >= 1 - EDGE_MARGIN


def make_adapter(camera_id):
    """MODEL_PATH의 가중치로 DetectionAdapter를 만든다. 영상마다 새로 만들어 추적 상태를 초기화한다."""
    model_path = os.environ.get("MODEL_PATH")
    if not model_path or not Path(model_path).is_file():
        sys.exit("MODEL_PATH 환경변수에 가중치(.pt) 파일 경로를 지정하세요")
    from app.detection_adapter import DetectionAdapter  # ultralytics가 필요해 여기서 가져옴. MODEL_PATH를 직접 읽음

    return DetectionAdapter(camera_id)


def describe(values):
    """비율 목록의 분포 요약 문자열."""
    if not values:
        return "- (없음)"
    values = sorted(values)
    q = statistics.quantiles(values, n=10) if len(values) >= 2 else [values[0]] * 9
    return f"n={len(values)}, min {values[0]:.2f}, p10 {q[0]:.2f}, 중앙값 {statistics.median(values):.2f}, p90 {q[8]:.2f}, max {values[-1]:.2f}"


def main():
    """영상 1개를 처리해 이벤트·비율·요약을 쓴다."""
    import cv2  # PC 전용 의존성

    args = parse_args()
    video = Path(args.video)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = video.stem
    lying = parse_intervals(args.lying)
    roi_config = json.loads(Path(args.config).read_text(encoding="utf-8"))

    engine = RuleEngine(args.camera_id, roi_config)
    fall_rules = [r for r in engine._rules if isinstance(r, FallRule)]
    if not fall_rules:
        sys.exit("설정에 쓰러짐 규칙이 없습니다")
    rule = fall_rules[0]
    adapter = make_adapter(args.camera_id)

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        sys.exit(f"영상을 열 수 없습니다: {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    stride = max(1, round(fps / args.target_fps)) if args.target_fps else 1

    min_conf = roi_config["common"]["min_conf"]
    writer = None
    active = set()  # 진행 중 쓰러짐 이벤트의 track_id (그림 색상용)
    events = []
    rows = []
    index = -1
    seq = 0
    while True:
        ok, image = cap.read()
        if not ok:
            break
        index += 1
        if index % stride:
            continue
        ts = round(index * 1000 / fps)
        frame_input = adapter.process_frame(image, seq, ts, "recv")
        out = engine.process(frame_input)
        seq += 1
        width, height = frame_input["width"], frame_input["height"]
        for obj in out["objects"]:
            ratio = pixel_aspect_ratio(obj["bbox"], width, height)
            rows.append({
                "frame_seq": frame_input["frame_seq"], "ts": ts, "track_id": obj["track_id"],
                "class": obj.get("class", ""), "conf": obj["conf"], "bbox": json.dumps(obj["bbox"]),
                "ratio": round(ratio, 3) if ratio is not None else "",
                "eligible": obj["track_id"] is not None and obj["conf"] >= min_conf,
                "in_roi": rule.roi_id in obj["roi_ids"], "edge": touches_edge(obj["bbox"]),
                "lying_label": in_intervals(ts, lying) if lying else "",
            })
        for event in out["events"]:
            if event["type"] == "fall":
                events.append(event)
                (active.discard if event["state"] == "end" else active.add)(event["track_id"])
                print(json.dumps(event, ensure_ascii=False))

        if args.annotate:
            if writer is None:
                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                writer = cv2.VideoWriter(str(out_dir / f"{stem}_annotated.mp4"), fourcc, fps / stride, (width, height))
            for obj in out["objects"]:
                x1, y1, x2, y2 = obj["bbox"]
                p1 = (int(x1 * width), int(y1 * height))
                p2 = (int(x2 * width), int(y2 * height))
                ratio = pixel_aspect_ratio(obj["bbox"], width, height) or 0
                color = (0, 0, 255) if obj["track_id"] in active else (
                    (0, 165, 255) if obj.get("class") == "fall" else (0, 200, 0))
                cv2.rectangle(image, p1, p2, color, 2)
                cv2.putText(image, f"id{obj['track_id']} {obj.get('class', '')} r{ratio:.2f}", (p1[0], max(15, p1[1] - 5)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1)
            cv2.putText(image, f"{ts / 1000:.1f}s", (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            writer.write(image)
    cap.release()
    if writer is not None:
        writer.release()

    with open(out_dir / f"{stem}_events.jsonl", "w", encoding="utf-8") as f:
        for event in events:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
    if rows:
        with open(out_dir / f"{stem}_ratios.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    summary = build_summary(video, fps, stride, rule, events, rows, lying)
    (out_dir / f"{stem}_summary.md").write_text(summary, encoding="utf-8")
    print(summary)


def build_summary(video, fps, stride, rule, events, rows, lying):
    """영상 1개의 요약(마크다운). result.md에 붙여 넣는 용도."""
    lines = [
        f"### {video.name}",
        f"- fps {fps:.1f}, 처리 간격 {stride}프레임, 판정 fall 클래스 · "
        f"hold_ms {rule.hold_ms} · clear_ms {rule.clear_ms} (비율 참고 기준 {RATIO_REF})",
        "",
        "| 시각(s) | track_id | state | entered_at(s) | ended_at(s) | end_reason | 가장자리 bbox |",
        "|---|---|---|---|---|---|---|",
    ]
    for e in events:
        ended = f"{e['ended_at'] / 1000:.1f}" if e["ended_at"] is not None else ""
        lines.append(
            f"| {e['ts'] / 1000:.1f} | {e['track_id']} | {e['state']} | {e['entered_at'] / 1000:.1f} | "
            f"{ended} | {e['end_reason'] or ''} | {'예' if touches_edge(e['bbox']) else ''} |"
        )
    if not events:
        lines.append("| (쓰러짐 이벤트 없음) | | | | | | |")

    in_roi = [r for r in rows if r["eligible"] and r["in_roi"] and r["ratio"] != ""]  # 판정 대상만
    lines.append("")
    if lying:
        lying_ratios = [r["ratio"] for r in in_roi if r["lying_label"]]
        standing_ratios = [r["ratio"] for r in in_roi if not r["lying_label"]]
        below = sum(1 for v in lying_ratios if v < RATIO_REF)
        lines += [
            f"- 누운 구간 비율: {describe(lying_ratios)}",
            f"- 서 있는(그 밖) 구간 비율: {describe(standing_ratios)}",
            f"- 누운 구간 안에서 참고 기준 미만 객체-프레임: {below}/{len(lying_ratios)}",
        ]
        for start, end in lying:
            starts = [e for e in events if e["state"] == "start" and start <= e["ts"] <= end + rule.clear_ms]
            delay = f"{(starts[0]['ts'] - start) / 1000:.1f}s" if starts else "start 없음"
            lines.append(f"- 누운 구간 {start / 1000:.1f}~{end / 1000:.1f}s: 누운 시각 → start {delay}")
    else:
        lines.append(f"- 전체 비율(ROI 안): {describe([r['ratio'] for r in in_roi])}")
    fall_rows = [r for r in in_roi if r["class"] == "fall"]
    lines.append(f"- fall 클래스 객체-프레임: {len(fall_rows)}/{len(in_roi)}")
    if lying:
        lines.append(f"- 누운 구간 안 fall 클래스: {sum(1 for r in fall_rows if r['lying_label'])}"
                     f"/{sum(1 for r in in_roi if r['lying_label'])}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
