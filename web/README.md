# web

관제 웹: 로그인, 실시간 대시보드(WebRTC · 실시간 검출 박스), SSE 이벤트 알림, 이벤트 목록, 이벤트 상세(녹화 구간 영상 · 대상 박스 · 시간축 · VLM 판정 · 관제 판단 · 출동 정보), ROI 설정, 라벨 검토.

- 실시간 영상 테스트: 아래 "실시간 영상(WHEP) 로컬 시험" 참고
- 녹화 구간 재생: E-02 `clip.url` 우선, 없으면 E-04
- 백엔드 API 규격: [API 설계서](https://docs.google.com/document/d/1ZdEd1qQpPxYBZ21JE0b4eYpRaWI70soh7Z_xQDmAwcM/edit?usp=sharing) (응답 예시: `docs/interface/mock/api/`)
- 프론트엔드 프레임워크: React 19 + Vite 8 + TypeScript 6 (ESLint 10)

## 실행 방법

> Node 24 LTS 권장 (최소 조건은 `package.json`의 `engines`: `^20.19.0 || ^22.13.0 || >=24`)

명령은 `web/` 폴더에서 실행합니다.

```powershell
cd web
npm ci                       # 의존성 설치 (아래 "의존성 설치" 참고)
copy .env.example .env       # 처음 1회. 환경변수 파일 (아래 "환경변수" 참고)
npm run dev                  # 개발 서버 → http://localhost:5173
```

- 개발 모드(`npm run dev`)이고 `VITE_ENABLE_MOCK=true`(기본)이면 MSW mock API가 켜집니다. 브라우저 콘솔에 `[MSW] Mocking enabled.`가 보이면 정상입니다. 실제 백엔드와 연동해 시험할 때는 `VITE_ENABLE_MOCK=false`로 두면 `/api` 요청이 `API_PROXY_TARGET`으로 넘어갑니다. mock 모드에서는 proxy를 켜지 않으므로 `/api` 요청은 백엔드로 가지 않습니다. mock이 없는 `/api/v1` API는 MSW가 501(`MOCK_NOT_IMPLEMENTED`)로 응답하고, 그 밖의 `/api` 요청은 404가 되며 콘솔에 경고가 남습니다. 운영 빌드(`npm run build`)에는 mock이 들어가지 않습니다.

| 명령 | 용도 |
|---|---|
| `npm run dev` | 개발 서버 (http://localhost:5173) |
| `npm run lint` | ESLint 검사 |
| `npm run build` | 타입 검사 + 배포용 빌드 (`dist/`, 커밋하지 않음) |
| `npm run preview` | 빌드 결과 미리 보기 |
| `npm run mock:sync` | `docs/interface/mock/api/sse_stream.txt`를 mock 폴더로 복사. 원본이 바뀌었을 때만 실행 |

## 환경변수
값은 `web/.env`에 두고(커밋하지 않음), 새 변수는 `web/.env.example`에 이름과 공개 가능한 기본값만 추가합니다. Vite는 `web/` 폴더의 환경변수 파일만 읽고(저장소 루트의 `.env`는 읽지 않음), 같은 변수가 `web/.env.local`에도 있으면 그 값을 씁니다. 브라우저에서 쓰는 변수는 이름이 `VITE_`로 시작해야 합니다.

| 이름 | 기본값 | 설명 |
|---|---|---|
| `VITE_API_BASE_URL` | `/api/v1` | 백엔드 API 주소 (API 설계서 2.1 Base URL) |
| `VITE_ENABLE_MOCK` | `true` | 개발 모드에서 MSW mock 사용 여부. `false`면 실제 백엔드로 요청 |
| `VITE_LIVE_BBOX_DELAY_MS` | `0` | 대시보드 실시간 검출 박스(S-02)를 받은 뒤 이 시간(ms)만큼 늦춰 그림. 박스가 영상보다 앞서 보이면 늘려서 맞춤 (WebRTC 화면 지연 보정, 실측 후 조정) |
| `API_PROXY_TARGET` | `http://127.0.0.1:8000` | 개발 서버가 `/api` 요청을 넘길 백엔드 주소. `VITE_ENABLE_MOCK=false`일 때만 사용. `vite.config.ts`에서만 읽으므로 `VITE_` 접두어를 붙이지 않음. Windows에서 `localhost`가 `::1`로 풀리면 `127.0.0.1`에만 열린 백엔드에 붙지 못하므로 `127.0.0.1`로 씀 |

## 로그인(W-00) 시험
모든 화면은 로그인한 뒤에 열립니다.
- mock 모드: 시험 계정은 `src/mocks/fixtures/auth.ts`에 있습니다. 한 번 로그인하면 새로고침하거나 개발 서버를 다시 켜도 유지됩니다
- 백엔드와 시험할 때(`VITE_ENABLE_MOCK=false`): 백엔드의 로그인 API(A-01~A-04)와 계정이 필요합니다. 로그인 API가 없는 서버에 연결하면 화면에 들어갈 수 없습니다

mock 모드에서는 브라우저 콘솔의 `__mockAuth`로 아래 상황을 만들 수 있습니다.
- 세션 만료: 로그인한 뒤 `__mockAuth.expire()`를 입력하고 다른 메뉴로 옮기면 로그인 화면에 "로그인이 만료되었습니다. 다시 로그인하십시오."가 나옵니다
- 실시간 연결이 끊겨서 만료를 알게 되는 경우: `http://localhost:5173/?mock_sse=drop`을 엽니다. 약 40초 뒤 헤더에 "실시간 연결 끊김"이 보이면 5초 안에 `__mockAuth.expire()`를 입력합니다. 다시 연결하다가 만료를 알게 되어 같은 안내가 나옵니다
- API 실패: `__mockAuth.fail('logout')`(`'login'` · `'me'` · `'renew'`도 가능)을 입력하면 `__mockAuth.restore()`를 부를 때까지 그 요청이 500으로 실패합니다

세션은 처음 열 때와 그 뒤 5분마다 연장합니다(A-04). 대시보드는 화면이 보이는 동안, 다른 화면은 최근 5분 안에 마우스나 키보드를 썼을 때만 연장합니다. 간격은 `src/hooks/useSessionRenewal.ts`의 `RENEW_INTERVAL_MS`입니다.

## 실시간 영상(WHEP) 로컬 시험
대시보드는 C-01의 `webrtc_url`(WHEP 주소)로 MediaMTX에 연결합니다. 값이 `null`이면 연결하지 않고 "영상 연결 전입니다."를 보입니다.

1. 저장소 루트에서 MediaMTX를 켭니다: `docker compose up -d mediamtx`. 브라우저에서 `http://localhost:8889/cam1`이 재생되면 정상입니다 (cam1은 반복 영상. 로컬 cam2는 가상 카메라라 `compose.demo.yaml`을 덧붙여 띄울 때만 재생되고, 아니면 "영상을 불러오지 못했습니다."로 보입니다)
2. mock 모드(`VITE_ENABLE_MOCK=true`)는 mock 카메라의 `webrtc_url`이 `http://localhost:8889/cam1/whep`이라 그대로 재생됩니다
3. 백엔드와 시험할 때는 루트 `.env`에 `WEBRTC_BASE_URL=http://localhost:8889`를 넣고 백엔드를 다시 시작한 뒤, `web/.env`를 `VITE_ENABLE_MOCK=false`로 둡니다. 백엔드에 로그인 API(A-01~A-04)가 있어야 화면에 들어갈 수 있습니다
4. 시연 영상(cam1 침입 · 배회, cam2 야간 쓰러짐)으로 볼 때는 `docker compose -f compose.yaml -f compose.demo.yaml up -d --force-recreate mediamtx gst-engine`으로 띄웁니다(GPU PC는 `-f compose.gpu.yaml`도 붙임, 영상 파일 준비는 저장소 루트의 `infra/README.md` 2-5)

- 같은 카메라는 타일·썸네일·크게 보기에 함께 보여도 연결 하나를 같이 씁니다
- 연결에 실패하면 2초부터 최대 30초까지 간격을 늘려 가며 다시 연결합니다. 카메라가 연결 끊김(offline)이면 연결하지 않습니다
- 연결 상태는 Chrome `chrome://webrtc-internals`에서 볼 수 있습니다
- 영상이 보이면 실시간 검출 박스(S-02 `/stream/detections`)를 겹쳐 그립니다. mock 모드는 MSW가 움직이는 박스를 보내므로, MediaMTX를 켜서 cam1 영상이 보이면 박스도 보입니다. 실제 박스는 엔진(`gst-engine`)과 백엔드를 띄우고(시연 영상은 위 `compose.demo.yaml`) `VITE_ENABLE_MOCK=false`로 확인합니다
  - 사람은 흰색, 진행 중 이벤트 대상은 빨강 박스입니다. 박스 위 번호 라벨("#n", "대상 #n")은 현재 숨김입니다(팀 결정)
  - 엔진이 추적 번호를 붙이지 못한 박스(`track_id`가 `null`)는 그리지 않습니다

## 이벤트 상세(W-03) 시험
- mock 모드: MSW는 녹화 영상 파일이 없어 녹화 상태 안내(반영 중 · 보관 만료 · 녹화 없음 · 영상 서버 꺼짐)와 시간축, 판정 · 판단 · 출동 카드를 확인합니다. 상태별로 확인할 이벤트 ID는 `src/mocks/fixtures/detailScenarios.ts` 위쪽 주석 표에 있습니다
- 실제 재생: 아래 조회 mock 서버를 샘플 영상과 함께 띄우면 이벤트 03(E-04 재생, 녹화 공백)과 13(`clip.url` 직접 재생)에서 영상 · 대상 박스 · 감시 구역을 확인할 수 있습니다
- 대상 박스 위 번호 라벨은 대시보드와 같이 숨깁니다(팀 결정)

### W-03용 조회 mock 서버로 시험
이 서버에는 로그인 API가 없어 지금은 화면에 들어갈 수 없습니다. 서버에 로그인 API(A-01~A-04)가 추가된 뒤 아래 방법으로 시험합니다.

백엔드 조회 mock 서버(저장소 루트의 `backend/README.md`)를 8001로 띄우고 `API_PROXY_TARGET=http://127.0.0.1:8001`, `VITE_ENABLE_MOCK=false`로 둡니다. 이벤트 목록, 이벤트 상세, 대시보드 선택 상태(근거 스냅샷 · 구간 재생 · VLM 판정)를 확인할 수 있습니다. 샘플 영상 준비는 `backend/README.md`를 따릅니다. 이 서버는 카메라 목록(C-01)과 S-01을 제공하지 않아 카메라 칸이 비고 헤더에 연결 끊김이 표시됩니다.

## ROI 설정(W-04) 시험
헤더 [ROI 설정]은 카메라 목록(C-01)의 첫 카메라로, 대시보드 카메라 타일의 [ROI 설정]은 그 카메라로 이동합니다. 아래 순서는 mock 모드(`VITE_ENABLE_MOCK=true`) 기준입니다. mock의 저장 검사는 실제 백엔드 R-02와 같은 조건으로 맞춰 두었습니다.

- mock의 ROI 설정은 브라우저 탭 안에만 저장되고, 새로고침하면 처음 값으로 돌아갑니다
- 브라우저 콘솔에서 `__mockRoi`로 저장 상태를 바꿀 수 있습니다(`src/mocks/handlers/rois.ts`)
- 새 침입 규칙의 기본 시간대는 22:00~07:00입니다. 낮에 시험하려면 시간대를 바꾸거나 "항상 적용"으로 둡니다

| 콘솔 명령 | 하는 일 |
|---|---|
| `__mockRoi.get('cam1')` | 지금 저장된 설정(`config_version`, `rois`)을 봅니다 |
| `__mockRoi.bump('cam1')` | 다른 사용자가 먼저 저장한 것처럼 버전만 올립니다. 이 상태에서 [저장]하면 409 충돌 안내가 나오고 최신 설정을 다시 불러옵니다 |
| `__mockRoi.reset('cam2')` | 한 번도 저장하지 않은 상태(버전·공통 설정 없음, 화면 전체 ROI만)로 바꿉니다. 화면을 다시 열면 반영됩니다 |
| `__mockRoi.restore('cam2')` | 처음 값으로 되돌립니다 |

확인할 것
1. `/roi/cam1`에서 배회 체류 시간을 45로 바꾸고 [저장] → "저장했습니다."
2. 체류 시간을 5로 바꾸고 [저장] → 입력칸 아래 범위 오류와 "입력값을 확인하십시오."
3. [새 ROI 그리기]로 점을 찍고 첫 점을 누르거나 Enter → "새 구역 n"이 생깁니다. 규칙 없이 [저장]하면 "규칙을 하나 이상 추가하십시오." [+ 규칙 추가]의 [침입 · 이탈]은 두 규칙을 함께 추가하고, 카드의 [삭제]로 함께 지웁니다
4. [꼭짓점 편집]에서 꼭짓점 끌기, 변 가운데 점 끌어 추가, 고른 꼭짓점 Delete(3개 미만은 안 됨), Ctrl+Z 되돌리기
5. 고친 뒤 다른 메뉴나 카메라로 옮기면 "저장하지 않은 변경 내용이 있습니다." 확인 창

편집 캔버스 배경은 실시간 영상 한 프레임(정지 화면)입니다. 저장소 루트에서 `docker compose up -d mediamtx`로 영상 서버를 켜면 cam1 정지 화면이 보이고, 도구 막대 오른쪽 [새로 고침]으로 다시 잡습니다. 영상 서버가 꺼져 있거나 영상 주소가 없으면 어두운 바탕에서 편집합니다.

## 라벨 검토(W-05) 시험
- mock 모드에서 헤더 "라벨 검토"로 들어갑니다. 대기열은 라벨이 없는 이벤트이고(1차는 관제 판단 조건 없음), 기본 기간은 최근 7일, 기본 정렬은 과거순입니다
- mock 이벤트는 대부분 2026년 11월 날짜라 최근 7일에는 거의 없습니다. 기간에서 "전체 기간"을 고르면 모두 보입니다(주소에 `period=all`이 남아 새로고침해도 유지)
- 단축키: `1` 사람, `2` 오탐. 오른쪽 입력 패널에 초점이 있을 때만 동작합니다(대기열·영상·필터를 조작하는 중이나 메모 입력칸에 글자를 입력하는 중에는 동작하지 않음). 화면을 열거나 항목이 바뀌면 입력 패널로 초점이 옮겨져 바로 쓸 수 있습니다
- 오탐이면 원인을 하나 골라야 [저장]이 켜지고, "기타"일 때만 메모 입력칸이 보입니다
- 저장하면 대기열 행 상태와 진행률이 바뀌고 다음 미입력 항목으로 넘어갑니다. 판단이 애매한 항목은 대기열에서 다른 행을 눌러 옮깁니다
- 영상에는 대상 탐지 박스를 항상 그리고, 감시 구역은 그리지 않습니다
- 대기열은 한 번에 최대 500건만 받습니다. 남은 이벤트가 있으면 대기열 맨 아래 [더 불러오기]로 다음 500건을 이어 받습니다. 진행률의 미입력 건수는 전체 건수입니다
- [더 불러오기] 확인: 브라우저 콘솔에서 `__mockEvents.addUnlabeled()`로 최근 7일에 라벨 없는 이벤트 7,000건(하루 약 1,000건)을 더하고 라벨 검토 화면을 다시 엽니다. 건수는 `addUnlabeled(1200)`처럼 바꿀 수 있고, `__mockEvents.removeAdded()`로 뺍니다(`src/mocks/handlers/events.ts`). 더한 이벤트는 대시보드·이벤트 목록에도 보이고 새로고침하면 사라집니다
- 저장 실패 확인: 이벤트 `9191f183-ff04-4bc8-baaf-cc105801279e`(11-23 23:42:00, 가상 카메라 2 · 침입)는 MSW가 라벨 저장에 500을 돌려줍니다
- mock 라벨과 진행률은 새로고침하면 처음 상태로 돌아갑니다

## 의존성 설치
의존성 파일(`package.json`, `package-lock.json`)은 이 폴더 안에 둡니다.

- **처음 설치할 때와 이후 다시 설치할 때 모두 `npm ci`** 를 씁니다. `package-lock.json`에 적힌 버전 그대로 설치합니다.
- `npm install`(패키지 이름 없이)은 쓰지 않습니다. lock 파일이 바뀌어 팀원끼리 충돌이 생길 수 있습니다.
- 라이브러리 추가는 **웹 담당자**가 `npm install <패키지명>`으로 하고, `package.json`과 `package-lock.json`을 **함께 커밋**합니다.
- `npm ci`는 기존 `node_modules`를 지우고 새로 설치합니다. 다른 팀원이 라이브러리를 추가했다면 pull 받은 뒤 `npm ci`를 다시 실행합니다.
