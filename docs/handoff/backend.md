# 백엔드 작업 인계 (12/09 기준)

백엔드(WBS 3.9 DB 구현 → 3.14 MQTT 구독·저장 → 3.15 1차 이벤트 API·SSE)를 시작하기 전에 읽는 문서입니다. 규격의 원본은 Google Docs 명세이고, 이 문서는 백엔드에 필요한 결정과 위치만 모았습니다. 명세와 이 문서가 다르면 명세가 맞습니다.

## 1. 정해진 것

| 항목 | 내용 | 근거 |
|---|---|---|
| 언어·프레임워크 | Python 3.12, FastAPI, aiomqtt(MQTT 구독), SSE | README 2장 (12/07 확정) |
| DB | PostgreSQL, SQLAlchemy · Alembic. AWS는 RDS db.t4g.micro 단일 AZ(SSL, 자동 백업 7일) | README 2장, 인프라 구성도 3.1 |
| 관제 단위 | 이벤트 단위(사람 1명 × ROI 1개 × 판정 종류 1개). 사건(incident) 테이블 없음. 겹친 이벤트 묶음은 웹 표시만 | DB 설계서 v0.7 보완, 12/05 멘토링 |
| 테이블 | cameras, detection_frames, events, dispatches, operators (5개) | DB 설계서 v0.7 보완 |
| 탐지 모델 | `yolo26s-person-fall-v7`, 운영 conf 0.10 (detections의 `model`, rule의 `min_conf` 예시값) | 탐지 명세 v0.9, 12/09 v3 채택 → 12/14 v4 → 1/2 v7(person · fall)로 변경 |
| 웹 | React 19 + Vite 8 + TypeScript 6 (`web/`, 개발 서버 5173) | PR #36 |

## 2. 명세 위치

| 문서 | 백엔드가 볼 곳 | 링크 |
|---|---|---|
| MQTT 메시지 규격서 v0.9 보완 | 1장 데이터 사전, 2.2 토픽·구독 QoS, 3.2 events 필드·시각 필드, 3.3 status, **4.3 받는 쪽 규칙** | https://docs.google.com/document/d/1IC5NPZc2t74nnrA2kH7XhERFyG2w68dWjfR_NBA9ugA/edit |
| 데이터베이스 설계서 v0.7 보완 | 테이블·컬럼·인덱스·저장 규칙 (3.9의 기준) | https://docs.google.com/document/d/1R-oqP8MymziAk1PY3bsvz74Sq7DC9USO8xCNoKDvta0/edit |
| API 설계서 v0.7 보완 | REST /api/v1, SSE S-01(알림)·S-02(실시간 검출), E-01 조회 | https://docs.google.com/document/d/1ZdEd1qQpPxYBZ21JE0b4eYpRaWI70soh7Z_xQDmAwcM/edit |
| 이벤트 판정 정의서 v0.9 | 6.0 공통 기준·시각 필드, 7.2 후속 처리 상태, 7.3 우선순위 | https://docs.google.com/document/d/1xRv6bvW_SWjGZI0UA5veMNllE2_FP5BWSbw4TIAuEVE/edit |
| VLM 입출력 명세 v0.8 | 3.24 VLM 연동 때 (지금은 불필요) | https://docs.google.com/document/d/1ryFzgtuLzSHOwIuyvoM5Wbt8eiM0atXDEka4NcbdD6U/edit |
| 저장소 | 샘플 메시지 `docs/interface/samples/`, 발행 스크립트 `publish_samples.ps1`, API mock `docs/interface/mock/api/` | 이 저장소 |

`backend/README.md`에 적힌 `docs/interface/mqtt_message_spec.md`·`api_spec.md`는 저장소에 없습니다. 위 Google Docs가 원본입니다. README를 고칠 때 링크로 바꿉니다.

## 3. 구독·저장 규칙 (3.14, MQTT 규격서 4.3)

- 고정 클라이언트 ID(`backend-{번호}`) + clean_session=false(MQTT 5: clean_start=false + session expiry)로 접속
- 구독 QoS: `cctv/+/detections` 0, `cctv/+/events`·`cctv/+/status` **1** (0으로 구독하면 꺼져 있던 동안의 events가 쌓이지 않음)
- events는 `(event_id, seq)`로 중복 제거. 이미 받은 seq 이하는 무시
- 처음 보는 `event_id`가 update·end로 와도 이벤트를 새로 만듦 (엔진 큐가 넘치면 start가 버려질 수 있음, 이때 snapshot·frame_objects 없음)
- `status.state = "offline"`이면 그 카메라의 진행 중 이벤트를 `end_reason: engine_offline`, `ended_at` = 그 카메라에서 마지막으로 받은 detections의 ts(없으면 마지막 events 메시지의 ts)로 닫음. 그 뒤 같은 이벤트의 end가 와도 오류로 보지 않음
- 시각은 BIGINT(UTC epoch ms), `rule`은 JSON으로 통째 저장(해석하지 않음)
- 모르는 필드는 무시, 모르는 열거값은 저장하되 후속 처리 건너뜀, `schema_version` major가 다르면 로그 남기고 버림
- LWT status는 `schema_version`·`camera_id`·`state` 외 모두 null, `ts`도 null → 받은 시각 사용

### 시각 필드에서 놓치기 쉬운 것 (12/09 엔진 구현 기준)

| end_reason | ended_at | 메시지 ts |
|---|---|---|
| condition_cleared | ROI를 벗어난 첫 프레임 | 벗어난 뒤 clear_ms가 지난 프레임 |
| track_lost | 마지막으로 본 프레임 | track_lost_ms가 지난 프레임 |
| **schedule_ended** | **시간대 구간의 끝 시각** (예: 07:00:00.000) | 시간대 밖 첫 프레임 (clear_ms 대기 없음) |
| config_changed · engine_stop | 메시지 ts | 같음 |
| instant (이탈) | started_at | 같음 |
| engine_offline (백엔드 전용) | 위 규칙 | 백엔드가 닫은 시각 |

- `duration_ms`는 end면 `ended_at − entered_at`, 그 외 `ts − entered_at`
- 재생 구간: `entered_at − 10초 ~ (ended_at 또는 started_at) + 10초`

## 4. 개발 방법

- 엔진 없이 개발: Mosquitto만 띄우고 샘플을 발행해 구독·저장을 시험 (`docs/interface/samples/README.md`)
  ```powershell
  docker compose up -d mosquitto
  powershell -ExecutionPolicy Bypass -File .\docs\interface\samples\publish_samples.ps1 -Scenario intrusion
  ```
  `intrusion`을 두 번 발행하면 같은 event_id의 seq 0·1·4가 두 번 와서 중복 제거를 시험할 수 있음. `all` 뒤에는 offline이 retain으로 남으므로 `-Scenario status`로 복구(engine_offline 종료 시험에도 사용)
- 로컬 브로커는 1883 익명, AWS는 터널 안 `10.8.0.1:8883` TLS(자체 CA)·계정(`backend`)·ACL. 브로커 주소·계정·CA 경로·DB 주소는 코드에 고정하지 않고 `.env`에서 읽고, `.env.example`에는 이름만 추가
- 컨테이너화: `backend/Dockerfile`, 루트 `compose.yaml`에 `backend` 서비스 추가. 로컬 DB는 `profiles: local` 컨테이너
- DB 재부팅·아침 기동(수 분) 동안 연결 재시도 (인프라 점검표 A3)

## 5. 일정 (WBS)

| WBS | 내용 | 기간 | 완료 기준 |
|---|---|---|---|
| 3.9 | DB 구현: 테이블·인덱스(DB 설계서 v0.7 보완), Alembic 마이그레이션 | 12/09 ~ 12/10 | 스키마·마이그레이션 |
| 3.14 | MQTT 구독·저장 (위 3장) | 12/10 ~ 12/12 | events·detections 저장 |
| 3.15 1차 | event.created SSE, 이벤트 목록 기본 조회, 가능하면 S-02(부족하면 가장 먼저 뺌) | 12/15 ~ 12/18 | 12/18 중간 발표 시연 |

- 12/16 엔진·백엔드 코드 리뷰(강찬식), 12/22 백엔드 인계(윤수연 → 강찬식). 2차(3.15 나머지·3.17·3.21 등)는 강찬식 담당
- 중간 발표 시연 카드는 snapshot 없이 진행(12/08 팀 결정)

## 6. 팀 규칙

- 브랜치 `feature/{이슈번호}-{설명}` → develop 대상 PR, 이슈 1개 = PR 1개, merge commit만
- 커밋 `[타입(범위)] 제목`, 범위 = 폴더 이름(`backend`). 커밋 메시지에 Co-Authored-By 등 도구 서명 줄을 넣지 않음
- PR 본문: 변경 내용 / 테스트 방법 / 변경 전후 수치 / 체크리스트 / 관련 이슈(`Resolves: #`)
- 명령 예시는 Git Bash 기준(샘플 발행 스크립트만 PowerShell)
- 규격 변경은 문서 먼저: 이슈 → `[docs(interface)]` PR(명세·samples) → 리뷰 → 구현 PR
- 비밀정보는 `.env`에만. 가중치(`.pt`)·데이터·녹화본은 저장소에 올리지 않음
