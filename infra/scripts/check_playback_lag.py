"""MediaMTX 녹화 지연 확인 스크립트

녹화 중인 카메라 경로에 대해 Playback 서버의 /list를 반복 조회해서
"지금 시각"과 "꺼낼 수 있는 녹화의 끝 시각"의 차이(녹화 지연)를 잰다.
그다음 /get으로 최근 구간을 실제로 받아 길이를 확인한다.

사용 예:
    python infra/scripts/check_playback_lag.py --host http://localhost:9996 --path cam1
    python infra/scripts/check_playback_lag.py --host http://mediamtx:9996 --path cam1 --rounds 30 --interval 1

서버들의 시계가 NTP로 맞춰져 있어야 지연 값이 의미가 있다.
"""

import argparse
import json
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone


def rfc3339(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_rfc3339(s: str) -> datetime:
    # MediaMTX는 나노초 자릿수를 줄 수 있어 마이크로초까지만 남긴다
    s = s.replace("Z", "+00:00")
    if "." in s:
        head, rest = s.split(".", 1)
        frac, tz = rest[:-6], rest[-6:]
        s = f"{head}.{frac[:6]}{tz}"
    return datetime.fromisoformat(s)


def http_get(url: str, timeout: float = 10.0) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return resp.read()


def list_spans(host: str, path: str, since: datetime):
    q = urllib.parse.urlencode({"path": path, "start": rfc3339(since)})
    return json.loads(http_get(f"{host}/list?{q}"))


def measure_lag(host: str, path: str, rounds: int, interval: float):
    print("회차 | 지금(UTC)                | 녹화 끝(UTC)             | 지연(초)")
    lags = []
    for i in range(1, rounds + 1):
        now = datetime.now(timezone.utc)
        try:
            spans = list_spans(host, path, now - timedelta(minutes=2))
        except Exception as e:  # noqa: BLE001
            print(f"{i:>4} | /list 실패: {e}")
            time.sleep(interval)
            continue
        if not spans:
            print(f"{i:>4} | 최근 2분 안에 녹화가 없음 (record 설정, 송출 여부 확인)")
            time.sleep(interval)
            continue
        last = spans[-1]
        end = parse_rfc3339(last["start"]) + timedelta(seconds=float(last["duration"]))
        lag = (now - end).total_seconds()
        lags.append(lag)
        print(f"{i:>4} | {rfc3339(now)} | {rfc3339(end)} | {lag:6.2f}")
        time.sleep(interval)
    if lags:
        print(f"\n지연 최소 {min(lags):.2f}초 / 최대 {max(lags):.2f}초 / 평균 {sum(lags)/len(lags):.2f}초")
        print("최대값이 recordPartDuration 근처면: 녹화 중인 구간도 거의 바로 꺼낼 수 있음")
        print("최대값이 recordSegmentDuration 근처까지 커지면: 구간(segment)이 닫혀야 꺼낼 수 있음")


def try_recent_clip(host: str, path: str, back_s: float, dur_s: float, out: str):
    start = datetime.now(timezone.utc) - timedelta(seconds=back_s)
    q = urllib.parse.urlencode(
        {"path": path, "start": rfc3339(start), "duration": f"{dur_s}", "format": "mp4"}
    )
    url = f"{host}/get?{q}"
    print(f"\n/get 요청: 지금 − {back_s}초부터 {dur_s}초")
    try:
        data = http_get(url, timeout=30)
    except Exception as e:  # noqa: BLE001
        print(f"/get 실패: {e}")
        return
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "wb") as f:
        f.write(data)
    print(f"저장: {out} ({len(data):,} bytes)")
    print(f"실제 길이 확인: ffprobe -v error -show_entries format=duration -of csv=p=0 {out}")
    print(f"요청한 {dur_s}초보다 짧으면, 그 차이만큼 아직 꺼낼 수 없는 구간이 있다는 뜻")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="http://localhost:9996")
    ap.add_argument("--path", default="cam1")
    ap.add_argument("--rounds", type=int, default=20)
    ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--back", type=float, default=20.0, help="/get 시작을 지금보다 몇 초 앞으로 둘지")
    ap.add_argument("--dur", type=float, default=18.0, help="/get으로 받을 길이(초)")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "recent_clip.mp4"),
                    help="저장 경로. 기본값은 스크립트 옆 out/ 폴더 (*.mp4는 .gitignore 대상)")
    args = ap.parse_args()

    measure_lag(args.host, args.path, args.rounds, args.interval)
    try_recent_clip(args.host, args.path, args.back, args.dur, args.out)


if __name__ == "__main__":
    main()
