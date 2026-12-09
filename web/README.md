# web

실시간 대시보드(WebRTC), SSE 기반 이벤트 알림, 이벤트 페이지(구간 영상 · 바운딩 박스 · VLM 판정 결과), 모바일 출동 알림 화면.

- 실시간 영상 테스트: `docker compose up mediamtx` 후 `http://localhost:8889/cam1` (WebRTC)
- 녹화 구간 재생: MediaMTX Playback API (`:9996`)
- 백엔드 API 규격: `docs/interface/api_spec.md`
- 프론트엔드 프레임워크: React 19 + Vite 8 + TypeScript 6 (ESLint 10)

## 실행 방법

> Node 24 LTS 권장 (최소 조건은 `package.json`의 `engines`: `^20.19.0 || ^22.13.0 || >=24`)

명령은 `web/` 폴더에서 실행합니다.

```powershell
cd web
npm ci          # 의존성 설치 (아래 "의존성 설치" 참고)
npm run dev     # 개발 서버 → http://localhost:5173
```

| 명령 | 용도 |
|---|---|
| `npm run dev` | 개발 서버 (http://localhost:5173) |
| `npm run lint` | ESLint 검사 |
| `npm run build` | 타입 검사 + 배포용 빌드 (`dist/`, 커밋하지 않음) |
| `npm run preview` | 빌드 결과 미리 보기 |

## 환경변수
(작성 예정 · 값은 루트 `.env`에 두고 `.env.example`에 이름만 추가)

## 의존성 설치
의존성 파일(`package.json`, `package-lock.json`)은 이 폴더 안에 둡니다.

- **처음 설치할 때와 이후 다시 설치할 때 모두 `npm ci`** 를 씁니다. `package-lock.json`에 적힌 버전 그대로 설치합니다.
- `npm install`(패키지 이름 없이)은 쓰지 않습니다. lock 파일이 바뀌어 팀원끼리 충돌이 생길 수 있습니다.
- 라이브러리 추가는 **웹 담당자**가 `npm install <패키지명>`으로 하고, `package.json`과 `package-lock.json`을 **함께 커밋**합니다.
- `npm ci`는 기존 `node_modules`를 지우고 새로 설치합니다. 다른 팀원이 라이브러리를 추가했다면 pull 받은 뒤 `npm ci`를 다시 실행합니다.
