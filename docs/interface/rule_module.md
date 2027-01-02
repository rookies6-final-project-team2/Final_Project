# 판정 규칙 모듈 입출력 (3.11 · 3.12 · 3.30 공통)

> 작성 12/07 · 기준: 이벤트 판정 정의서 v0.9(6장, 12장 D-3·D-6 확정), MQTT 메시지 규격서 v0.9(3.1 · 3.2 · 3.4) · 보완 12/09(3장: PR #34 침입 구현 중 정한 경계값·쿨다운·schedule_ended 시각) · 12/12(3장 쓰러짐: 진행 조건·시각 필드·width/height 없을 때·가장자리 bbox 제외)
> 목적: 탐지 어댑터(3.11, 이주혁), 판정 규칙(3.12 침입·배회 김지우, 3.30 쓰러짐 윤수연), 엔진 연동(이주혁)을 **따로 개발해도 그대로 붙도록** 입출력을 먼저 고정합니다.

## 1. 위치와 역할 나누기

```
frame(numpy) ──▶ [탐지 어댑터 3.11] ──▶ FrameInput ──▶ [규칙 모듈 3.12·3.30] ──▶ FrameOutput ──▶ [엔진 발행부] ──▶ MQTT
                  모델·추적·정규화                        ROI 판정·이벤트 상태                   schema_version·snapshot 등 추가
```

| 모듈 | 담당 | 하는 일 | 하지 않는 일 |
|---|---|---|---|
| 탐지 어댑터 | 이주혁 | 모델 추론(모델별 imgsz · 운영 임계값), 추적(ByteTrack, track_id), bbox 0~1 정규화 | ROI 판정 |
| 규칙 모듈 | 김지우(침입·배회), 윤수연(쓰러짐) | 기준점 계산, `roi_ids` 채우기, min_conf 적용, 이벤트 start · update · end 상태 관리, `event_id` · `seq` 발급 | 모델 호출, MQTT 발행, 이미지 저장 |
| 엔진 발행부 | 이주혁(연동), 서다영(3.6 발행) | `schema_version` · `config_source` · `config_version` · `snapshot` · `frame_objects` 붙여 발행 | 판정 |

- 규칙 모듈은 **순수 Python, 시계를 쓰지 않음**: 시간은 입력 `ts`(epoch ms)만 씁니다. 그래서 samples나 저장된 detections로 단위 테스트가 됩니다.
- 위치(제안): `engine/app/rules/` (`__init__.py`, `engine.py`, `intrusion.py`, `loitering.py`, `fall.py`, `geometry.py`)

## 2. 인터페이스

```python
class RuleEngine:
    def __init__(self, camera_id: str, roi_config: dict) -> None: ...
        # roi_config = MQTT 규격서 3.4 형식 (samples/roi_cam1.json)

    def process(self, frame: dict) -> dict: ...
        # 프레임마다 1번. 입력 FrameInput, 출력 FrameOutput

    def update_config(self, roi_config: dict, ts: int) -> list[dict]: ...
        # 설정 변경. 진행 중 이벤트를 end_reason="config_changed"로 닫은 event 목록을 돌려주고 새 기준으로 다시 판정

    def close_all(self, ts: int, reason: str = "engine_stop") -> list[dict]: ...
        # 엔진 정상 종료 때. 진행 중 이벤트를 모두 end
```

### 2.1 FrameInput (탐지 어댑터 → 규칙 모듈)

MQTT detections(3.1)에서 엔진이 채울 값만 뺀 형태입니다.

```json
{
  "frame_seq": 1530,
  "ts": 1795445017123,
  "ts_source": "ntp",
  "width": 1280,
  "height": 720,
  "objects": [
    { "track_id": 7, "class": "person", "conf": 0.912, "bbox": [0.4123, 0.3011, 0.4987, 0.882] }
  ]
}
```

- `bbox`는 정규화 `[x1, y1, x2, y2]`, 원점 왼쪽 위
- `class`는 탐지 모델 클래스 이름. v7(1/2~)은 `person` · `fall`, 그 전 1클래스 모델은 모두 `person`. 침입 · 배회 · 이탈은 클래스와 상관없이 사람으로 판정하고, 쓰러짐만 `fall`을 봄
- `objects`에는 **모델 운영 임계값 이상**만 들어옴 (v3 0.10, 12/09 채택. 이전 v2는 0.11)
- `track_id`가 `null`인 객체는 판정에 쓰지 않음 (추적이 아직 안 붙음)
- 추적기는 ByteTrack(Ultralytics 기본 설정에서 시작, BoT-SORT 비교는 시연 뒤). `track_buffer`(프레임 수)는 `track_lost_ms`보다 길게 둔다. 예: 15fps에서 기본 30프레임 = 2초 > `track_lost_ms` 1500ms. 짧으면 추적기가 먼저 `track_id`를 버려서 시작 전 트랙 소실·추적 끊김 규칙이 의도대로 동작하지 않음 (탐지 명세 v0.9)

### 2.2 FrameOutput (규칙 모듈 → 엔진 발행부)

```json
{
  "objects": [
    { "track_id": 7, "class": "person", "conf": 0.912, "bbox": [0.4123, 0.3011, 0.4987, 0.882], "roi_ids": ["roi-store", "roi-full"] }
  ],
  "events": [
    {
      "event_id": "3f1c2a9e-6b1d-4c3e-9a51-2d7c0f8e4b11",
      "seq": 0,
      "camera_id": "cam1",
      "type": "intrusion",
      "state": "start",
      "roi_id": "roi-store",
      "track_id": 7,
      "entered_at": 1795445016123,
      "started_at": 1795445017123,
      "ts": 1795445017123,
      "ts_source": "ntp",
      "ended_at": null,
      "duration_ms": 1000,
      "end_reason": null,
      "bbox": [0.4123, 0.3011, 0.4987, 0.882],
      "conf": 0.912,
      "rule": { "type": "intrusion", "min_ms": 1000, "clear_ms": 2000, "schedule": { "tz": "Asia/Seoul", "windows": [ { "days": [1,2,3,4,5,6,7], "start": "22:00", "end": "07:00" } ] }, "min_conf": 0.10, "track_lost_ms": 1500, "cooldown_ms": 10000 }
    }
  ]
}
```

- `objects`: 입력 objects에 `roi_ids`를 붙인 것 (기준점이 들어간 ROI, `enabled: false` 포함). 엔진은 이것을 그대로 detections로 발행
- `events`: 이 프레임에서 생긴 이벤트 메시지 0개 이상. 필드는 MQTT 3.2에서 `schema_version`, `config_source`, `config_version`, `snapshot`, `frame_objects`를 **뺀 나머지 전부**
- `event_id`는 start 때 UUID v4로 발급, `seq`는 같은 이벤트 안에서 0부터 1씩
- `rule`은 그 판정에 실제로 쓴 값 전부 (판정별 키 + `schedule` + common 3개)

## 3. 판정 규칙 (판정 정의서 v0.9 요약)

| 항목 | 규칙 |
|---|---|
| 기준점 | bbox 하단 중심 `((x1+x2)/2, y2)`. 이 점이 다각형 안이면 ROI 안. 경계 위는 안으로 취급. 세부 규칙(하단 두 점 등)은 TC-16 실험 후 선택(4.3) |
| min_conf (D-6 확정) | `conf < min_conf`인 객체는 **판정에만** 쓰지 않음(`roi_ids`는 채움). 기본값 = 모델 운영 임계값. 관제 웹에서는 보이지 않고 수정할 수 없으며, 오탐 많은 카메라만 개발팀이 서버 설정(백엔드가 config/roi common에 채워 발행)으로 올림(12/11) |
| 시간대 | `schedule`이 null이면 항상 판정. 진행 중 시간대가 끝나면 시간대 밖 첫 프레임에서 `clear_ms` 대기 없이 바로 `schedule_ended`로 end(`ended_at` = 구간의 끝 시각, 예: 07:00:00.000). `end < start`면 다음 날까지 (22:00~07:00). 자정을 넘는 구간은 시작한 날 요일 기준(끝나는 쪽도 같은 기준). 예: days에 월요일만 있으면 월요일 22:00 ~ 화요일 07:00이 감시 시간이고 화요일 07:00에 schedule_ended. days에 화요일만 있으면 화요일 00:00~07:00은 감시 안 함(월요일 밤 시간대 소속). 시간대 시작 전부터 ROI 안에 있던 대상은 시간대 시작부터 min_ms를 셈. 예: 21:59:59 진입 → entered_at 22:00:00, start 22:00:01(min_ms 1000). 감시 시간 전 체류는 침입이 아니므로 entered_at·duration_ms·재생 구간에서 제외 |
| 추적 끊김 | 진행 중 이벤트의 대상이 `track_lost_ms` 동안 안 보이면(안 보인 시간 ≥ `track_lost_ms`, 같은 값인 프레임에서 바로) `track_lost`로 end, `ended_at` = 마지막으로 본 프레임 ts. 마지막 관측 이후 시간은 체류 시간에 더하지 않음. ROI 밖으로 나간 뒤 안 보여도 같음: `clear_ms`는 대상이 보이는 프레임에서만 세므로 `track_lost`로 end(12/11 확정, #79) |
| 시작 전 트랙 소실 | start 전 대상이 `track_lost_ms` 이내로 안 보였다가 같은 `track_id`로 돌아오면 `entered_at`을 이어서 씀(안 보인 시간 ≤ `track_lost_ms`면 유지). 더 길면(초과) 후보를 버리고, 다시 나타나면 새 `entered_at`으로 시작. 추적기가 새 `track_id`를 주면 다른 사람으로 봄(알려진 한계) |
| 쿨다운 | 같은 (track_id, roi_id, type)은 end 후 `cooldown_ms` 동안 다시 만들지 않음(시작 전 후보도 만들지 않음). 쿨다운은 `ended_at`이 아니라 **end 메시지 `ts`**부터 셈(`condition_cleared`에서 `clear_ms`만큼 짧아지지 않게). 다른 사람은 독립 |
| update | 진행 중 5초마다 1번 (엔진 상수) |
| 침입 | 시간대 안에서 기준점이 ROI 안에 `min_ms` 이상 → start(`started_at` = 조건 만족 프레임). 벗어나고 `clear_ms` 지나면 `condition_cleared` end |
| 배회 (D-3 확정) | 기준점이 ROI 안에 `dwell_ms` 이상(10초~10분) → start. `clear_ms` 안에 돌아오면 체류 시간을 **이어서** 셈(밖에 있던 시간 포함). `clear_ms`가 지나면 start 전에는 체류 시간 초기화, start 후에는 `condition_cleared` end. start 전 후보가 ROI 밖에서 마지막으로 보인 뒤 안 보이게 되면(가려짐·화면 밖·미검출을 구분하지 않음) 안 보이는 시간도 **밖에 있던 시간으로 셈**(마지막 위치 기준). `clear_ms`가 지나면 후보를 버리고, 다시 나타나면 체류 시간을 처음부터 셈(12/11 확정, #43). 시작 전 트랙 소실 규칙은 ROI 안팎과 관계없이 함께 적용되어, `track_lost_ms`가 먼저 지나면 그 규칙으로도 버림(둘 중 먼저 지나는 쪽, #79) |
| 쓰러짐 (3.30) | 조건 = 기준점이 ROI(roi-full) 안 **그리고** 객체 `class`가 **`fall`**(탐지 모델 v7 person · fall 2클래스, 1/2 변경. 이전 bbox 가로/세로 비율 규칙 `aspect_ratio_min`은 정면 · 위에서 본 쓰러짐을 못 잡아 제거: `model/experiments/fall_2class_v7_960/summary.md` 9절). 조건이 `hold_ms` 이상 이어지면 start(`entered_at` = 조건을 처음 만족한 프레임, `started_at` = hold_ms를 채운 프레임). start 전에 조건이 깨지면(`person`으로 바뀌거나 ROI 밖) 후보를 바로 버리고, 다시 만족한 프레임부터 새로 셈. 안 보이거나 `conf < min_conf`인 프레임은 조건 깨짐이 아니라 시작 전 트랙 소실 규칙을 따름. start 후 조건이 깨진 상태가 `clear_ms` 이상 → `condition_cleared` end(`ended_at` = 조건이 처음 깨진 프레임). `clear_ms` 안에 다시 만족하면 같은 이벤트로 이어감. 기준값은 임시(2000 · 3000), 4.3에서 확정. 한 사람 위에 `person` · `fall` 박스가 함께 나오면 탐지 어댑터의 중복 박스 제거가 `fall`을 남김(`engine/app/box_filter.py`). 화면 가장자리 제외(12/12, 잘린 bbox 비율 오탐용)는 비율 규칙과 함께 없앰 |
| 이탈 | 3.19(12/21~)에서 구현. D-1 확정(12/09): 침입 이력(같은 `track_id`, `lookback_ms` 안)이 있는 사람의 기준점이 출입구 ROI 안에서 마지막으로 보인 뒤 `track_lost_ms` 동안 다시 보이지 않으면 start, 바로 end(`instant`). 가상선은 쓰지 않음. 이번 모듈은 `leaving` 규칙을 읽기만 하고 판정하지 않음 |
| 시각 필드 | `entered_at` = max(기준점이 ROI에 들어온 첫 프레임 ts, 해당 시간대 구간의 시작 시각). 쓰러짐은 "ROI에 들어온 첫 프레임" 대신 "조건을 처음 만족한 프레임", `condition_cleared`의 `ended_at`은 "조건이 처음 깨진 프레임"(쓰러짐 행). schedule이 null이면 들어온 첫 프레임 ts, `duration_ms` = end는 `ended_at − entered_at`, 그 외 `ts − entered_at`. `condition_cleared`의 `ended_at` = 벗어난 첫 프레임 ts, `schedule_ended`의 `ended_at` = 시간대 구간의 끝 시각(감시 시간 밖은 `duration_ms`에 넣지 않음). bbox·conf = ts 프레임에서 본 대상 값(start·update·end 공통). track_lost면 마지막으로 본 프레임 값. schedule_ended는 `ts` = 시간대 밖 첫 프레임이고 bbox·conf도 그 프레임 값(대상이 안 보이면 마지막으로 본 값) |
| ts 처리 | `ts_source`가 `recv`인 프레임도 판정에 그대로 쓰고, 이벤트의 `ts_source`는 그 프레임 값을 복사. `ts`가 직전 처리 `ts`보다 작거나 같으면 `roi_ids`만 채우고 판정 타이머는 건드리지 않음(로그만 남김). `ts`가 앞으로 크게 건너뛰면 그 사이는 안 보인 것으로 보고 시작 전 트랙 소실·추적 끊김 규칙을 그대로 적용 |

## 4. 테스트

- 설정: `docs/interface/samples/roi_cam1.json`
- 기대 메시지 형식: `samples/event_start.json`, `event_end.json`, `event_loitering_start.json`, `event_fall_start.json`과 필드가 같아야 함 (엔진이 붙이는 5개 필드 제외)
- 판정 TC: 판정 정의서 11장 (시연용 침입·배회 TC는 12/12 김지우, 쓰러짐 TC 1개는 12/15 윤수연)

## 5. 바꿀 때

입출력을 바꿔야 하면 혼자 바꾸지 않고 이 문서를 먼저 고친 `[docs(interface)]` PR → 김지우 · 이주혁 · 윤수연 리뷰 후 머지합니다.
