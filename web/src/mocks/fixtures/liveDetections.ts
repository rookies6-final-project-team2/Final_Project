import type { LiveDetectionObject, LiveDetectionsEventData } from '../../types/stream.ts'

// S-02 실시간 검출 mock (API 설계서 4.1 event: detections). 화면 확인용 추가 데이터
// 시작 값은 docs/interface/samples/detections.json (cam1, track 7, bbox). S-02는 conf·class·roi_ids를 보내지 않는다
// mock 이벤트(fixtures/events.ts)와 track_id를 맞춰 강조 규칙을 확인한다
//  - cam1 track 7: 침입 이벤트가 끝남 → 흰색 박스
//  - cam1 track 12: 진행 중 쓰러짐 → 빨강 박스. 10번에 1번 메시지에서 빠진다(깜빡임 확인)
//  - cam1 track 15: 진행 중 배회. 주기 앞 12초만 나오고 사라진다(1초 뒤 지워짐 확인)
//  - cam1 track 21: 주기 20초부터 등장. S-01 mock이 연결 약 30초 뒤 이 track의 새 침입을 보내므로, 다음 주기(연결 약 50초 뒤)부터 빨강 박스로 보인다
//  - cam1 번호 없음(null) 1개: 그려지지 않아야 한다 (추적 안 붙은 낮은 conf 탐지 흉내, 오른쪽 끝 0.86~0.93)
//  - cam1 가장자리 track 31: 왼쪽 끝에 붙고 위아래로 거의 꽉 찬 박스 (박스가 영상 끝에서 잘리지 않는지 확인. 라벨 위치는 SHOW_BOX_LABELS를 켰을 때)
//  - 주기 끝 2초는 objects 빈 목록 (그 카메라 박스를 바로 모두 지움)
//  - cam2 track 4(진행 중 침입, 빨강)·3(흰색). compose.demo.yaml로 띄웠거나 실물 카메라가 연결됐을 때만 cam2 영상이 보여 박스도 보인다
// objects 순서는 메시지마다 섞는다 (실제 엔진처럼 순서가 매번 다름)

/** 한 주기 길이. 이 주기로 같은 장면을 되풀이한다 */
export const LIVE_CYCLE_MS = 30_000
/** 주기 끝의 빈 목록 구간 */
const EMPTY_TAIL_MS = 2_000

type Box = [number, number, number, number]

/** 출처: docs/interface/samples/detections.json objects[0].bbox (track 7) */
const SAMPLE_BBOX: Box = [0.4123, 0.3011, 0.4987, 0.882]

const shift = ([x1, y1, x2, y2]: Box, dx: number, dy = 0): Box => [x1 + dx, y1 + dy, x2 + dx, y2 + dy]
const round = (box: Box): Box => box.map((v) => Math.round(v * 10_000) / 10_000) as Box

function shuffle<T>(items: T[]): T[] {
  const out = [...items]
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[out[i], out[j]] = [out[j], out[i]]
  }
  return out
}

function cam1Objects(t: number, tick: number): LiveDetectionObject[] {
  const p = t / LIVE_CYCLE_MS
  const objects: LiveDetectionObject[] = [
    // 좌우로 천천히 오간다
    { track_id: 7, bbox: shift(SAMPLE_BBOX, 0.12 * Math.sin((2 * Math.PI * t) / 10_000)) },
    // track_id null: 화면에 박스가 없어야 정상
    { track_id: null, bbox: shift([0.86, 0.42, 0.93, 0.9], 0.005 * Math.sin(t / 300)) },
    { track_id: 31, bbox: [0, 0.02, 0.11, 0.97] },
  ]
  // 대각선으로 움직이고, 10번에 1번은 빠진다
  if (tick % 10 !== 3) objects.push({ track_id: 12, bbox: shift([0.12, 0.3, 0.2, 0.8], 0.3 * p, 0.08 * p) })
  if (t < 12_000) objects.push({ track_id: 15, bbox: shift([0.66, 0.28, 0.73, 0.78], -0.1 * (t / 12_000)) })
  if (t >= 20_000) objects.push({ track_id: 21, bbox: shift([0.74, 0.34, 0.81, 0.88], -0.08 * ((t - 20_000) / 10_000)) })
  return objects
}

function cam2Objects(t: number): LiveDetectionObject[] {
  return [
    { track_id: 4, bbox: shift([0.3, 0.25, 0.4, 0.85], 0.1 * Math.sin((2 * Math.PI * t) / 15_000)) },
    { track_id: 3, bbox: [0.6, 0.3, 0.68, 0.82] },
  ]
}

/**
 * 연결 뒤 elapsedMs 시점의 카메라 검출. tick은 보낸 횟수(빠짐 흉내용)
 * 모르는 카메라는 빈 목록
 */
export function mockLiveDetections(cameraId: string, elapsedMs: number, tick: number): LiveDetectionsEventData {
  const t = elapsedMs % LIVE_CYCLE_MS
  const objects =
    t >= LIVE_CYCLE_MS - EMPTY_TAIL_MS
      ? []
      : cameraId === 'cam1'
        ? cam1Objects(t, tick)
        : cameraId === 'cam2'
          ? cam2Objects(t)
          : []
  return {
    camera_id: cameraId,
    ts: Date.now(),
    objects: shuffle(objects).map((o) => ({ ...o, bbox: round(o.bbox) })),
  }
}
