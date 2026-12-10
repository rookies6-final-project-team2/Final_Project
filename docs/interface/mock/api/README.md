# 웹 개발용 API mock

API 설계서 v0.7 보완(12/09) 필드 기준 mock입니다. 백엔드 이벤트 API 1차(3.15, 12/18)가 나오기 전까지 관제 웹(대시보드 · 이벤트 목록)은 이 파일로 개발합니다. `event_id` · 시각은 MQTT `samples/`와 같습니다.

| 파일 | API | 내용 |
|---|---|---|
| `events_list.json` | `GET /api/v1/events` (E-01) | `items` + `next_cursor`. 기본 정렬은 시작 최신순. 쓰러짐(진행 중) · 배회(진행 중, 즉시 판정 사람 아님 → LOW, 관제 라벨 오탐) · 침입(종료, 출동 안 함) 3건 |
| `sse_stream.txt` | `GET /api/v1/stream` (S-01) | `text/event-stream` 그대로. `camera.status` → `event.created` → `event.updated` → `ping` → `event.reviewed` 순서 예시 |
| `error_event_not_found.json` | 공통 오류 (2.3) | `{"error":{"code","message"}}` 형식 |

## 규칙 요약 (API 설계서 2장 · 4장 · 7.1)

- 시각은 UTC epoch ms 정수, 화면에서만 KST로 표시
- `event.created` data: `event_id, camera_id, type, track_id, started_at, updated_at, priority, review_status` → 카드를 바로 표시하고, 같은 `camera_id`의 S-02 검출에서 `track_id`가 같은 대상만 강조(없으면 강조 안 함)
- E-01 항목의 `reviewed_at`은 출동·출동 안 함을 결정한 시각(대기면 null), `dispatch_needed`는 배회·쓰러짐 구간 판정의 출동 권고(침입·이탈이거나 미판정이면 null, `type`·`clip_status`로 구분), `operator_label`은 `PERSON`·`FALSE_POSITIVE`·null
- 목록 필터는 같은 키 반복 = OR, 다른 키 = AND (판단 완료 탭: `?review_status=REJECTED&review_status=DISPATCHED`, 미입력 라벨: `&label=none`)
- `event.updated` data: `event_id, updated_at, priority` → 상세가 필요하면 `GET /events/{event_id}`(E-02)로 다시 조회
- 같은 카메라에서 시간이 겹친 이벤트는 웹이 묶어서 표시 (묶음 기준 시간은 추후 확정)
- `priority`가 `LOW`인 이벤트는 목록에서 뒤로 (목록에는 남김)
- SSE 재연결 시 `Last-Event-ID`를 보내고, 버퍼 밖이면 `GET /events?updated_since=`로 다시 맞춤

## 간단 mock 서버 (선택)

```powershell
# 저장소 루트에서. 목록 JSON만 필요하면 정적 서버로 충분
python -m http.server 8090 --directory docs/interface/mock/api
# → http://localhost:8090/events_list.json
```

SSE는 `sse_stream.txt`의 메시지를 몇 초 간격으로 내보내는 작은 서버나 MSW 핸들러로 흉내 냅니다.
