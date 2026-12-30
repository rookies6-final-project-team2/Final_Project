# mobile

출동 요원 앱: 배치된 출동 확인, 출동 상세(근거 스냅샷 · 상황 설명 · 인상착의), 처리 완료 보고. 안드로이드만 지원합니다.

- 화면 규격: [모바일 앱 화면설계서](https://docs.google.com/document/d/1XG6wstUEu1pqGOZOtZkloKNlKb4bmtq5UpYOsHOpsMI/edit?usp=sharing)
- 백엔드 API 규격: [API 설계서](https://docs.google.com/document/d/1ZdEd1qQpPxYBZ21JE0b4eYpRaWI70soh7Z_xQDmAwcM/edit?usp=sharing)
- 기술: React Native 0.88 + Expo SDK 58 + TypeScript 6 (화면 이동은 Expo Router)
- 현재 상태: 로그인, 내 출동, 출동 상세, 처리 완료 보고가 mock 데이터로 동작합니다. 서버 연결, 실시간 갱신, 푸시 알림은 아직 없습니다. 앱을 다시 켜면 로그인 화면부터 시작합니다

## 준비 (처음 한 번)

1. Node 24 LTS와 JDK 17을 설치합니다
2. [Android Studio](https://developer.android.com/studio)를 기본 설정으로 설치하고, Device Manager에서 가상 휴대폰을 하나 만듭니다
3. 환경변수를 등록하고 터미널을 새로 엽니다 (PowerShell)

```powershell
[Environment]::SetEnvironmentVariable('ANDROID_HOME', "$env:LOCALAPPDATA\Android\Sdk", 'User')
[Environment]::SetEnvironmentVariable('Path', [Environment]::GetEnvironmentVariable('Path', 'User') + ";$env:LOCALAPPDATA\Android\Sdk\platform-tools", 'User')
```

`adb devices`가 실행되면 준비가 끝난 것입니다. 코드는 VS Code에서 고치면 되고, Android Studio는 가상 휴대폰을 켤 때만 씁니다.

## 실행 방법

가상 휴대폰을 켠 뒤 `mobile/` 폴더에서 실행합니다. Expo Go 앱으로는 열지 않습니다.

```powershell
cd mobile
npm ci
npm run android
```

`npm run android`는 앱을 빌드해 설치하고 개발 서버까지 켭니다. 처음에는 필요한 파일을 내려받아 오래 걸립니다. 한 번 설치한 뒤에는 `npm start`로 개발 서버만 켜고 `a`를 누르면 앱이 열리며, 코드를 저장하면 화면에 바로 반영됩니다.

| 명령 | 용도 |
|---|---|
| `npm run android` | 앱 빌드 · 설치 + 개발 서버 |
| `npm start` | 개발 서버만 켜기 (앱이 이미 설치되어 있을 때) |
| `npm run lint` | ESLint 검사 |
| `npm run typecheck` | 타입 검사 |

### 다시 빌드해야 할 때

아래를 바꾸면 개발 서버만으로는 반영되지 않습니다. `android/` 폴더를 다시 만든 뒤 빌드합니다.

- `app.json`(앱 이름, 아이콘, 글꼴 등), `plugins/`, `react-native.config.js`
- 네이티브 코드가 들어 있는 라이브러리 추가

```powershell
npx expo prebuild --platform android
npm run android
```

`android/`는 자동으로 만들어지는 폴더라 커밋하지 않고 직접 고치지도 않습니다. 안드로이드 설정은 `app.json`이나 `plugins/`에서 바꿉니다.

### 라이브러리 추가

Expo 버전에 맞는 것을 골라 주는 `npx expo install <이름>`을 씁니다. `package.json`과 `package-lock.json`을 함께 커밋합니다.

## mock으로 화면 확인하기

백엔드 없이 앱 안의 mock이 API에 답합니다. 로그인하는 계정에 따라 보이는 상황이 다릅니다. 비밀번호는 모두 같고 `src/mocks/accounts.ts`의 `MOCK_PASSWORD`에 있습니다.

| 계정 | 확인할 수 있는 상황 |
|---|---|
| `responder01` | 진행 중 1건(이벤트 2개), 처리 완료 25건. 처리 완료 탭의 [더 보기], 진행 중 출동이 있을 때 로그아웃 확인. 출동 상세와 처리 완료 |
| `responder02` | 출동이 없을 때의 안내 |
| `responder03` | 출동 목록 조회 실패. 로그인하고 15초가 지난 뒤 [다시 시도]를 누르면 `responder01`과 같은 목록이 나옵니다. 처리 완료는 처음 한 번 실패하고 [다시 시도]하면 성공합니다 |
| `responder04` | 긴 카메라명, 상황 설명 없음, 앱이 모르는 이벤트 종류(`climbing`)와 그 상세를 볼 수 없을 때의 안내 |
| `operator01` | 출동 요원이 아닌 계정의 로그인 차단 |

출동 상세의 근거 스냅샷은 `responder01`에서 이벤트에 따라 다르게 나옵니다. 사진은 직접 그린 그림입니다.

| 이벤트 | 근거 스냅샷 |
|---|---|
| 진행 중 첫 번째 | 바로 나옵니다. 누르면 크게 보입니다 |
| 진행 중 두 번째 | "이미지를 준비하는 중입니다."가 보이다가 10~15초 뒤에 나옵니다. 앱을 켠 뒤 처음 볼 때만 그렇습니다 |
| 처리 완료의 이탈 | 다시 조회해도 없어 15~20초 뒤 "근거 이미지가 없습니다."로 바뀝니다 |
| 처리 완료의 쓰러짐 | 처음부터 없습니다 |

처리 완료한 출동은 앱을 다시 켜면 처음 상태로 돌아갑니다. 시각은 앱을 켠 때를 기준으로 만들어져 언제 열어도 오늘 출동이 보입니다. 응답은 `src/mocks/server.ts`, 출동 내용은 `src/mocks/dispatches.ts`, 상세 내용은 `src/mocks/events.ts`에서 바꿉니다.

가상 휴대폰은 기본 설정에서 PC 키보드로 입력하며 화면 키보드가 뜨지 않을 수 있습니다. 화면 키보드를 보려면 아래를 실행합니다.

```powershell
adb shell settings put secure show_ime_with_hard_keyboard 1
```

## 폴더 구조

```
mobile/
├── app.json                  앱 이름, 아이콘, 글꼴 등 앱 설정
├── react-native.config.js    쓰지 않는 네이티브 라이브러리를 빌드에서 제외
├── plugins/                  안드로이드 빌드 설정 (Windows 경로 길이 문제 해결)
├── assets/
│   ├── fonts/                Pretendard (OFL 라이선스)
│   └── images/               앱 아이콘과 시작 화면 그림(지금은 Expo 기본 그림), 로그인 배경 사진
└── src/
    ├── app/                  화면. 파일 경로가 화면 주소가 됨
    ├── components/           여러 화면이 함께 쓰는 부품. login/, dispatch/, detail/은 화면별 부품
    ├── hooks/                로그인·로그아웃, 출동 목록·상세 조회, 처리 완료
    ├── api/                  API 요청
    ├── mocks/                백엔드 대신 답하는 mock과 계정·출동·상세 데이터
    ├── types/                API 타입
    ├── lib/                  시각·상태·오류 문구 표시
    ├── session/              로그인한 사용자
    └── theme/                색과 글자 크기
```

| 화면 | 파일 |
|---|---|
| M-00 로그인 | `src/app/login.tsx` |
| M-01 내 출동 | `src/app/index.tsx` |
| M-02 출동 상세 | `src/app/events/[eventId].tsx` |

`src/app/_layout.tsx`가 로그인 여부에 따라 열 수 있는 화면을 정합니다.

## 화면을 만들 때

- 색은 `src/theme/colors.ts`의 이름으로만 쓰고, 글자는 `AppText`의 `variant`로 크기를 정합니다. 색 값은 관제 웹(`web/src/index.css`)과 같게 유지합니다
- 누를 수 있는 영역은 높이를 48 이상으로 합니다. 더 작게 보여야 하면 `hitSlop`으로 누르는 영역만 넓힙니다
- 안내 문구는 합니다체로 씁니다

## 문제 해결

| 증상 | 해결 |
|---|---|
| 빌드 중 `Filename longer than 260 characters` 또는 `ninja: error: mkdir` | Windows 경로 길이 제한입니다. `npx expo prebuild --platform android`로 `android/`를 다시 만들고 빌드합니다. 그래도 나면 저장소를 더 짧은 경로에 둡니다 |
| `SDK location not found` | `ANDROID_HOME`을 등록하고 터미널을 새로 엽니다 |
| 앱이 개발 서버를 찾지 못함 | 개발 서버가 켜져 있는지 보고 `adb reverse tcp:8081 tcp:8081`을 실행한 뒤 앱을 다시 엽니다 |
| 톱니바퀴 버튼이 화면을 가림 | 개발용 버튼입니다. 끌어서 옮길 수 있고, 배포용 앱에는 나오지 않습니다 |
