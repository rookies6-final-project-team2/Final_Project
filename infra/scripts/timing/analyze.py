"""
시험 결과 분석 (호스트 PC, 표준 라이브러리만 사용)

  # 5.3 연속 수신·반복 경계 (시험 A: 실제 송출 방식 ffmpeg -stream_loop)
  python infra/scripts/timing/analyze.py --rx timing_out/rx_A.csv
  # 5.1 녹화본 시간축 검증 (시험 A 결과 + 녹화본)
  python infra/scripts/timing/analyze.py --rx timing_out/rx_A.csv --clip timing_out/clip_A.csv
  # 5.3 송출→수신 지연 T_rx−T_tx, 기준 시각 오차 T_ref−T_tx (시험 B)
  python infra/scripts/timing/analyze.py --rx timing_out/rx_B.csv --tx timing_out/tx_B.csv
  # 5.1 실물 카메라(표식 없음): probe.py --grid 와 fetch_clip.py 결과의 grid 열로 프레임을 맞춤
  python infra/scripts/timing/analyze.py --rx timing_out/rx_cam3.csv --clip timing_out/clip_cam3.csv

판정 기준은 영상 스트림 명세서 5장·6.1 초안값 (15fps 1프레임 ≈ 67ms).
"""
import argparse
import csv
import statistics as st

ap = argparse.ArgumentParser()
ap.add_argument("--rx", required=True)
ap.add_argument("--tx")
ap.add_argument("--clip")
ap.add_argument("--fps", type=float, default=15)
a = ap.parse_args()
FRAME_MS = 1000 / a.fps


def pct(xs, p):
    xs = sorted(xs)
    if not xs:
        return float("nan")
    k = (len(xs) - 1) * p / 100
    lo = int(k)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def summary(name, xs, unit="ms"):
    if not xs:
        print(f"  {name}: 표본 없음")
        return
    print(f"  {name}: n={len(xs)} 중앙값={st.median(xs):.1f}{unit} P95={pct(xs, 95):.1f}{unit} "
          f"최댓값={max(xs):.1f}{unit} 최솟값={min(xs):.1f}{unit}")


def num(v, cast=float):
    return cast(v) if v not in ("", None) else None


def parse_grid(v):
    return [float(x) for x in v.split(";")] if v else None


def grid_match(clip, rx):
    """표식이 없을 때: 녹화본 프레임을 수신 프레임에 grid(4x4 밝기) 변화량으로 맞춘다.
    1) 녹화본 전체를 한 덩어리로 밀어 보며 변화량 차이가 가장 작은 시작 위치를 찾고
    2) 수신 쪽 누락에 대비해 프레임마다 앞뒤 2프레임 안에서 다시 고른다. 맞춘 (녹화본, 수신) 쌍 목록을 돌려줌"""
    cl = [c for c in clip if c["grid"] is not None and c["pts"] is not None]
    rr = [r for r in rx if r["grid"] is not None and r["ts"] is not None]
    if len(cl) < 3 or len(rr) < len(cl):
        return [], None

    def diff(seq, k):
        return [x - y for x, y in zip(seq[k + 1]["grid"], seq[k]["grid"])]

    cd = [diff(cl, k) for k in range(len(cl) - 1)]
    rd = [diff(rr, k) for k in range(len(rr) - 1)]

    def cost(u, v):
        return sum(abs(x - y) for x, y in zip(u, v)) / len(u)

    guess0 = cl[0]["req"] + cl[0]["pts"]
    starts = [j for j in range(len(rr) - len(cl) + 1) if abs(rr[j]["ts"] - guess0) <= 10000]
    if not starts:
        return [], None
    best = min(starts, key=lambda j: sum(cost(cd[k], rd[j + k]) for k in range(len(cd))) / len(cd))
    # 다시 고르는 범위는 처음 맞춘 위치(best + k)의 앞뒤 2프레임으로 고정한다.
    # 바로 앞 프레임 기준으로 고르면 화면이 멈춘 구간에서 짝이 한 칸씩 계속 밀려 수 초까지 어긋난다.
    pairs, costs = [], []
    for k in range(len(cd)):
        cands = range(max(0, best + k - 2), min(len(rd), best + k + 3))
        j = min(cands, key=lambda x: (cost(cd[k], rd[x]), abs(x - best - k)))
        costs.append(cost(cd[k], rd[j]))
        pairs.append((cl[k + 1], rr[j + 1]))
    motion = st.median(sum(abs(x) for x in d) / len(d) for d in rd) if rd else 0
    return pairs, (st.median(costs), motion)


rows = []
with open(a.rx) as f:
    for r in csv.DictReader(f):
        rows.append({
            "seq": int(r["frame_seq"]), "pts": num(r["pts_ms"]), "ts": num(r["ts_ms"], int),
            "recv": float(r["recv_ms"]), "fn": num(r["marker_frame"], int), "cy": num(r["marker_cycle"], int),
            "grid": parse_grid(r.get("grid")),
        })

# 회차 붙이기: 표식에 회차가 있으면(시험 B) 그대로, 없으면(시험 A) frame_no가 되돌아가는 지점으로 셈
has_cycle = any(r["cy"] for r in rows if r["cy"] is not None)
cyc, prev = 0, None
for r in rows:
    if r["fn"] is None:
        r["cycle"] = None
        continue
    if not has_cycle and prev is not None and r["fn"] < prev - a.fps:
        cyc += 1
    r["cycle"] = r["cy"] if has_cycle else cyc
    prev = r["fn"]
marked = [r for r in rows if r["fn"] is not None]

print(f"== 수신 기록 {a.rx}")
print(f"  전체 {len(rows)}프레임, 표식 못 읽음 {len(rows) - len(marked)}, "
      f"ts_source=recv(RTCP SR 전) {sum(r['ts'] is None for r in rows)}")
dur = (rows[-1]["recv"] - rows[0]["recv"]) / 1000 if len(rows) > 1 else 0
print(f"  수신 시간 {dur:.1f}초, 평균 {len(rows) / dur if dur else 0:.2f}fps")
resets = sum(1 for p, q in zip(rows, rows[1:]) if p["pts"] is not None and q["pts"] is not None and q["pts"] < p["pts"])
print(f"  pts 되돌아감(재연결 의심) {resets}회")

print("\n== [5.3] 엔진 기준 지연 recv − ts (MQTT delay_ms와 같은 값, ts_source=ntp)")
summary("recv−ts", [r["recv"] - r["ts"] for r in rows if r["ts"] is not None])

print("\n== [5.3] 회차별 누락·중복")
by_cycle = {}
for r in marked:
    by_cycle.setdefault(r["cycle"], []).append(r["fn"])
for c, fns in sorted(by_cycle.items()):
    s = set(fns)
    missing = (max(s) - min(s) + 1) - len(s)
    print(f"  회차 {c}: frame_no {min(s)}~{max(s)}, 받은 {len(fns)}, 누락 {missing}, 중복 {len(fns) - len(s)}")
print("  (첫·마지막 회차는 시험 시작·종료 때문에 잘린 것이 정상)")

print(f"\n== [5.3] 반복 경계 프레임 간격 (목표 ≤ {2 * FRAME_MS:.0f}ms = 2프레임)")
gaps = []
for p, q in zip(marked, marked[1:]):
    if q["cycle"] != p["cycle"]:
        g_recv = q["recv"] - p["recv"]
        g_ts = (q["ts"] - p["ts"]) if (p["ts"] and q["ts"]) else None
        gaps.append(g_recv)
        print(f"  회차 {p['cycle']}→{q['cycle']}: 마지막 frame_no {p['fn']} → 첫 frame_no {q['fn']}, "
              f"수신 간격 {g_recv:.1f}ms, ts 간격 {g_ts if g_ts is not None else '-'}ms, "
              f"{'통과' if g_recv <= 2 * FRAME_MS and q['fn'] == 0 else '확인 필요'}")
if not gaps:
    print("  경계 없음 → 영상 길이보다 오래 수신했는지 확인")

if a.tx:
    tx = {}
    with open(a.tx) as f:
        for r in csv.DictReader(f):
            tx[(int(r["cycle"]), int(r["frame_no"]))] = float(r["tx_ms"])
    d_rx, d_ref, unmatched = [], [], 0
    for r in marked:
        t = tx.get((r["cycle"], r["fn"]))
        if t is None:
            unmatched += 1
            continue
        d_rx.append(r["recv"] - t)
        if r["ts"] is not None:
            d_ref.append(r["ts"] - t)
    print(f"\n== [5.3] 송출 기록 {a.tx} 와 맞춘 결과 (짝 없음 {unmatched}, 송출 {len(tx)}프레임 중 수신 못함 "
          f"{len(tx) - len(d_rx)})")
    summary("수신 지연 T_rx−T_tx (목표 P95 ≤ 500ms)", d_rx)
    summary(f"기준 시각 오차 T_ref−T_tx (목표 ±{FRAME_MS:.0f}ms)", d_ref)

if a.clip:
    clip = []
    with open(a.clip) as f:
        for r in csv.DictReader(f):
            clip.append({"req": int(r["req_start_ms"]), "i": int(r["clip_idx"]), "pts": num(r["pts_ms"]),
                         "fn": num(r["marker_frame"], int), "grid": parse_grid(r.get("grid"))})
    req = clip[0]["req"]
    pts0 = next(c["pts"] for c in clip if c["pts"] is not None)
    # 같은 frame_no가 회차마다 있으므로, 녹화 시각과 가장 가까운 수신 프레임을 짝으로 고름
    idx = {}
    for r in marked:
        if r["ts"] is not None:
            idx.setdefault(r["fn"], []).append(r)
    off_abs, off_rel, first_ts = [], [], None
    use_grid = not any(c["fn"] is not None for c in clip) and any(c["grid"] for c in clip)
    if use_grid:
        pairs, q = grid_match(clip, rows)
        print(f"\n== [5.1] 실물 카메라 모드: 표식 대신 grid 로 맞춤 (짝 {len(pairs)})")
        if q:
            print(f"  맞춤 오차 중앙값 {q[0]:.3f}, 수신 프레임 간 변화량 중앙값 {q[1]:.3f} "
                  f"(오차가 변화량보다 충분히 작아야 믿을 수 있음. 비슷하면 화면에 움직임을 넣고 다시)")
        for c, r in pairs:
            if first_ts is None:
                first_ts = r["ts"]
            off_abs.append(req + c["pts"] - r["ts"])
            off_rel.append(req + (c["pts"] - pts0) - r["ts"])
    for c in ([] if use_grid else clip):
        if c["fn"] is None or c["pts"] is None or c["fn"] not in idx:
            continue
        guess = req + c["pts"]
        r = min(idx[c["fn"]], key=lambda x: abs(x["ts"] - guess))
        if first_ts is None:
            first_ts = r["ts"]
        off_abs.append(guess - r["ts"])
        off_rel.append(req + (c["pts"] - pts0) - r["ts"])
    print(f"\n== [5.1] 녹화본 시간축 검증 ({a.clip}, 녹화본 {len(clip)}프레임 중 짝 {len(off_abs)})")
    print(f"  녹화본 첫 프레임 pts = {pts0:.1f}ms, 첫 프레임의 엔진 ts − 요청 시작 = "
          f"{(first_ts - req) if first_ts else float('nan'):.1f}ms (음수면 키프레임으로 당겨진 양)")
    for name, offs in (("방식1 재생시각 = 요청 시작 + pts", off_abs), ("방식2 재생시각 = 요청 시작 + (pts − 첫 pts)", off_rel)):
        if not offs:
            continue
        spread = pct(offs, 95) - pct(offs, 5)
        med = st.median(offs)
        if spread <= FRAME_MS and abs(med) <= FRAME_MS:
            verdict = "통과 → A안"
        elif spread <= FRAME_MS:
            verdict = f"보정 후 통과 → A안 + 고정 보정값 {-med:.0f}ms"
        else:
            verdict = "실패(차이가 일정하지 않음) → B안 검토"
        print(f"  {name}: 차이 중앙값 {med:.1f}ms, 흔들림(P95−P5) {spread:.1f}ms, "
              f"최소 {min(offs):.1f} 최대 {max(offs):.1f} → {verdict}")
    print("  ※ 백엔드·웹이 실제로 쓸 방식(요청 시작 + video.currentTime)에 해당하는 줄로 판정")
