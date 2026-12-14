# web

실시간 대시보드(WebRTC), SSE 기반 이벤트 알림, 이벤트 페이지(구간 영상 · 바운딩 박스 · VLM 판정 결과), 모바일 출동 알림 화면.

- 실시간 영상 테스트: `docker compose up mediamtx` 후 `http://localhost:8889/cam1` (WebRTC)
- 녹화 구간 재생: MediaMTX Playback API (`:9996`)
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

- 개발 모드(`npm run dev`)이고 `VITE_ENABLE_MOCK=true`(기본)이면 MSW mock API가 켜집니다. 브라우저 콘솔에 `[MSW] Mocking enabled.`가 보이면 정상입니다. 실제 백엔드와 연동해 시험할 때는 `VITE_ENABLE_MOCK=false`로 두면 `/api` 요청이 `API_PROXY_TARGET`으로 넘어갑니다. mock 모드에서는 proxy를 켜지 않으므로, mock이 처리하지 못한 `/api` 요청은 백엔드로 가지 않고 404가 되며 콘솔에 경고가 남습니다. 운영 빌드(`npm run build`)에는 mock이 들어가지 않습니다.

| 명령 | 용도 |
|---|---|
| `npm run dev` | 개발 서버 (http://localhost:5173) |
| `npm run lint` | ESLint 검사 |
| `npm run build` | 타입 검사 + 배포용 빌드 (`dist/`, 커밋하지 않음) |
| `npm run preview` | 빌드 결과 미리 보기 |

## 환경변수
값은 `web/.env`에 두고(커밋하지 않음), 새 변수는 `web/.env.example`에 이름과 공개 가능한 기본값만 추가합니다. Vite는 `web/` 폴더의 `.env`만 읽으며, 브라우저에서 쓰는 변수는 이름이 `VITE_`로 시작해야 합니다.

| 이름 | 기본값 | 설명 |
|---|---|---|
| `VITE_API_BASE_URL` | `/api/v1` | 백엔드 API 주소 (API 설계서 2.1 Base URL) |
| `VITE_ENABLE_MOCK` | `true` | 개발 모드에서 MSW mock 사용 여부. `false`면 실제 백엔드로 요청 |
| `API_PROXY_TARGET` | `http://127.0.0.1:8000` | 개발 서버가 `/api` 요청을 넘길 백엔드 주소. `VITE_ENABLE_MOCK=false`일 때만 사용. `vite.config.ts`에서만 읽으므로 `VITE_` 접두어를 붙이지 않음. Windows에서 `localhost`가 `::1`로 풀리면 `127.0.0.1`에만 열린 백엔드에 붙지 못하므로 `127.0.0.1`로 씀 |

## 의존성 설치
의존성 파일(`package.json`, `package-lock.json`)은 이 폴더 안에 둡니다.

- **처음 설치할 때와 이후 다시 설치할 때 모두 `npm ci`** 를 씁니다. `package-lock.json`에 적힌 버전 그대로 설치합니다.
- `npm install`(패키지 이름 없이)은 쓰지 않습니다. lock 파일이 바뀌어 팀원끼리 충돌이 생길 수 있습니다.
- 라이브러리 추가는 **웹 담당자**가 `npm install <패키지명>`으로 하고, `package.json`과 `package-lock.json`을 **함께 커밋**합니다.
- `npm ci`는 기존 `node_modules`를 지우고 새로 설치합니다. 다른 팀원이 라이브러리를 추가했다면 pull 받은 뒤 `npm ci`를 다시 실행합니다.
