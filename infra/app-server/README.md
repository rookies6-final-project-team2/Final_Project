# app-server 배포 (AWS EC2)

인프라 구성도 v0.9 보완 3장 기준으로 AWS app-server(EC2 t3.large, Ubuntu 24.04)에 올리는 compose입니다. 저장소 루트 `compose.yaml`(PC 개발용)과 따로 씁니다. 모든 명령은 **이 폴더(`infra/app-server/`)에서** 실행합니다.

```
브라우저 ──80/443──▶ nginx ─┬─ /         웹 정적 파일 (web-dist/)
                            ├─ /api/     backend:8000 (REST · SSE)
                            └─ /webrtc/  mediamtx:8889 (WHEP) ─ 미디어 8189/udp ─▶ 브라우저
팀 GPU 서버 ══WireGuard 51820/udp══▶ 호스트 wg0 10.8.0.1 (wg-quick, compose 밖)
   gst-engine ──10.8.0.1:8883 TLS──▶ mosquitto ◀──mosquitto:8883 TLS── backend ──5432 SSL──▶ RDS
   수집 mediamtx ◀──rtsp://10.8.0.2:8554/camN (보는 사람이 있을 때만)── 송출 mediamtx
```

| 파일 | 내용 |
|---|---|
| `compose.yaml` | nginx · backend · mediamtx(송출) · mosquitto |
| `.env.example` | 복사해서 `.env` (RDS 주소, MQTT 비밀번호, Elastic IP 등) |
| `nginx/default.conf` | 웹 · `/api/`(SSE 포함) · `/webrtc/` 프록시, 요청 제한(limit_req) |
| `mosquitto/mosquitto.conf` | 8883 TLS만, 익명 금지, persistence (로컬 설정과 같은 세션 규칙) |
| `mosquitto/acl` | 계정별 토픽 권한 (engine-cam1~4 · backend. engine-cam3 · 4는 `.env`에 비밀번호가 있을 때만 계정 생성) |
| `mediamtx/mediamtx.yml` | WebRTC 송출 전용, cam1~cam4 를 터널로 끌어옴 (sourceOnDemand) |
| `scripts/make-certs.sh` | MQTT 자체 CA · 서버 인증서 만들기 (PC에서) |
| `scripts/setup-mosquitto.sh` | MQTT 계정 파일 만들기, 파일 권한 정리 (서버에서) |
| `compose.local-check.yaml` | PC에서 미리 확인할 때만 덧붙임 (RDS 대신 postgres 컨테이너) |

Git에 올리지 않는 것(`.gitignore`): `.env`, `certs/`, `ca-private/`, `ca-check/`, `mosquitto/runtime/`, `web-dist/`, `certbot-www/`. HTTPS 인증서는 저장소 밖 호스트 `/etc/letsencrypt/`에 있습니다

## 포트

| 호스트에 여는 포트 | 서비스 | 보안 그룹(app-sg) |
|---|---|---|
| 443/tcp | nginx (HTTPS) | 106.240.75.208/28 (실습실 대역. 팀원별 공인 IP가 달라 12/16 확장). 로그인 적용 후 전체 |
| 80/tcp | nginx (인증서 확인 파일 · https 이동만) | 0.0.0.0/0 (Let's Encrypt 확인 서버 주소를 알 수 없음, 12/30) |
| 8189/udp | mediamtx WebRTC 미디어 | 0.0.0.0/0 |
| 8883/tcp | mosquitto (TLS), **`10.8.0.1`에만 바인딩** | 열지 않음. 팀 GPU 서버는 터널 안에서 접속 |
| 51820/udp | 호스트 WireGuard (compose 밖) | 0.0.0.0/0 |

backend 8000, mediamtx 8889 · 9997, mosquitto 1883은 호스트에 열지 않습니다(3.3). 8883은 1차 테스트와 같이 터널 주소 `10.8.0.1`에만 바인딩합니다(`.env`의 `MQTT_BIND_IP`). 그래서 wg0가 docker보다 먼저 떠 있어야 하고, 처음 배포 4단계에서 그 순서를 고정합니다. 1차 테스트와 같이 SSM으로 접속하므로 22번도 열지 않습니다.

## PC에서 미리 확인 (Docker Desktop, Git Bash)

EC2 없이 compose · Nginx · MQTT TLS · 계정 · ACL이 맞는지 PC에서 먼저 봅니다. RDS 대신 `compose.local-check.yaml`의 postgres 컨테이너를 쓰고, WireGuard 터널과 영상 중계는 확인하지 않습니다. 컨테이너 이름(mosquitto · backend · mediamtx)이 루트 compose 와 같으므로, 루트 compose 가 떠 있으면 저장소 루트에서 `docker compose --profile local down` 으로 먼저 내립니다. PC의 80번 포트를 쓰는 프로그램도 먼저 끕니다.

```bash
# 저장소 루트에서: backend 이미지를 직접 빌드 (Docker Hub 에 rookies6-backend:develop 이 생기기 전)
docker build -t ekrong01/rookies6-backend:develop ./backend

cd infra/app-server
CA_DIR=ca-check bash scripts/make-certs.sh     # 확인용 임시 CA (실제 CA 키 ca-private/ 와 섞이지 않게)
# nginx 443 용 자체 서명 인증서 (서버의 Let's Encrypt 인증서 대신, compose.local-check.yaml 이 마운트)
mkdir -p ca-check/letsencrypt/live/13.124.117.211
MSYS_NO_PATHCONV=1 openssl req -x509 -newkey rsa:2048 -nodes -days 7 -subj "/CN=localhost" \
  -keyout ca-check/letsencrypt/live/13.124.117.211/privkey.pem -out ca-check/letsencrypt/live/13.124.117.211/fullchain.pem
cp .env.example .env
# .env 에 아래 값만 넣기
#   PUBLIC_IP=127.0.0.1
#   MQTT_BIND_IP=127.0.0.1      (PC에는 10.8.0.1 이 없음)
#   DATABASE_URL=postgresql+asyncpg://app:app-local-check@db:5432/app
#   MQTT_BACKEND_PASSWORD=test-backend
#   MQTT_ENGINE_CAM1_PASSWORD=test-cam1
#   MQTT_ENGINE_CAM2_PASSWORD=test-cam2
bash scripts/setup-mosquitto.sh

C="docker compose -f compose.yaml -f compose.local-check.yaml"
$C up -d db mosquitto
sleep 5
$C run --rm backend alembic upgrade head
$C run --rm backend python -m app.db.seed
$C up -d backend nginx mediamtx
$C ps                                             # backend (healthy)
curl -s -o /dev/null -w "%{http_code}\n" http://localhost/   # 301 (https 로 이동)
curl -sk https://localhost/api/v1/health           # {"status":"ok"} (자체 서명이라 -k)
$C logs backend | grep "MQTT 구독 시작"             # mosquitto:8883 client_id=backend-1
```

엔진 대신 샘플 이벤트를 발행해 DB까지 들어가는지 봅니다(저장소 루트의 `docs/interface/samples` 사용).

```bash
MSYS_NO_PATHCONV=1 docker run --rm --network team2-app_default \
  -v "$(pwd -W)/certs/ca.crt:/ca.crt:ro" -v "$(cd ../../docs/interface/samples && pwd -W):/s:ro" \
  eclipse-mosquitto:2.1.2-alpine mosquitto_pub -h mosquitto -p 8883 --cafile /ca.crt \
  -u engine-cam1 -P test-cam1 -t cctv/cam1/events -q 1 -f /s/event_start.json
curl -sk https://localhost/api/v1/events           # items 에 cam1 intrusion 1건
```

같은 명령에서 `-P wrong`(틀린 비밀번호)으로 바꾸면 `not authorised`로 거부됩니다. 끝나면 정리합니다.

```bash
$C down -v
rm -rf certs ca-check mosquitto/runtime .env      # PC 확인용으로 만든 파일. ca-private/(실제 CA 키)는 지우지 않음
```

## 처음 배포

EC2에는 SSM Session Manager로 접속하고, 1차 테스트와 같이 root로 작업합니다(`sudo -i`).

### 0. 1차 테스트 컨테이너 내리기

1차 테스트의 `mosquitto-tls`(10.8.0.1:8883)와 `mediamtx-send`(8189/udp)가 떠 있으면 포트가 겹칩니다. 먼저 내립니다. WireGuard(`wg-quick@wg0`)와 `~/team02-ca`는 그대로 둡니다.

```bash
docker ps --format '{{.Names}}\t{{.Ports}}'
cd ~/team02-test && docker compose down     # mosquitto-tls
docker rm -f mediamtx-send                  # 없으면 "No such container" (괜찮음)
```

### 1. 서버에 받기

```bash
git clone https://github.com/rookies6-final-project-team2/final_project.git ~/final_project
cd ~/final_project/infra/app-server
```

### 2. MQTT 인증서 (1차 테스트 CA 재사용)

1차 테스트에서 만든 `~/team02-ca`의 CA와 서버 인증서를 그대로 씁니다. SAN이 `10.8.0.1` · `10.0.1.10` · `mosquitto`로 이 compose와 같고, PC · 엔진이 이미 그 `ca.crt`를 갖고 있어서 다시 나눠 줄 필요가 없습니다.

```bash
mkdir -p certs
cp ~/team02-ca/ca.crt ~/team02-ca/server.crt ~/team02-ca/server.key certs/
openssl x509 -in certs/server.crt -noout -enddate -ext subjectAltName   # 만료일, SAN 확인
```

- `cp`로 가져온 파일은 root 600이라 mosquitto(uid 1883)가 `ca.crt`를 읽지 못합니다. 5단계 `setup-mosquitto.sh`가 `ca.crt` · `server.crt`를 644, `server.key`를 1883 · 600으로 맞춥니다
- CA 개인 키 `ca.key`는 `certs/`나 저장소에 넣지 않습니다. 서버는 인터넷에 열려 있으니 **PC로 옮기고 서버에서는 지우는 것을 권장**합니다
  1. 서버(SSM)에서 `sudo cat /root/team02-ca/ca.key` → `-----BEGIN`부터 `-----END ... KEY-----`까지 전체를 PC 저장소의 `infra/app-server/ca-private/ca.key`에 붙여 넣어 저장 (`ca-private/`는 `.gitignore`)
  2. PC(`infra/app-server` 폴더)에서 `openssl pkey -in ca-private/ca.key -noout`이 오류 없이 끝나면 OK (키 종류와 상관없이 확인됨)
  3. 2번이 OK일 때만 서버에서 `sudo shred -u /root/team02-ca/ca.key`
- 서버 인증서는 90일짜리입니다. 만료가 가까우면 PC의 `infra/app-server/certs/ca.crt`에 서버 `certs/ca.crt` 내용을 붙여 넣고 `bash scripts/make-certs.sh 10.0.1.10`으로 다시 서명해(같은 CA 재사용) 새 `server.crt` · `server.key`를 서버 `certs/`로 옮긴 뒤 `bash scripts/setup-mosquitto.sh && docker compose restart mosquitto`
- `scripts/make-certs.sh`는 위처럼 같은 CA로 서버 인증서를 다시 서명할 때와 CA를 새로 만들 때 씁니다. `ca-private/ca.key`가 없으면 CA를 새로 만들고, 그때는 새 `ca.crt`를 PC · 팀 GPU 서버에 다시 나눠 줘야 합니다

### 3. `.env` 채우기

```bash
cp .env.example .env && chmod 600 .env
nano .env
```

| 이름 | 값 |
|---|---|
| `APP_VERSION` | 배포할 이미지 태그 (`develop`, 시연·테스트는 `v0.1.0` 같은 정식 버전) |
| `PUBLIC_IP` | Elastic IP (EC2 콘솔 → 인스턴스 → 퍼블릭 IPv4 주소와 같은지 확인) |
| `DATABASE_URL` | `postgresql+asyncpg://사용자:비밀번호@<RDS 엔드포인트>:5432/DB이름?ssl=require` |
| `WEBRTC_BASE_URL` | `https://<Elastic IP>/webrtc` |
| `SESSION_COOKIE_SECURE` | `true` (배포본은 HTTPS라 세션 쿠키를 HTTPS에서만 전송) |
| `MQTT_BACKEND_PASSWORD` 등 3개 | `openssl rand -hex 16` 으로 만든 값. 엔진 비밀번호는 팀 GPU 서버 `.env`와 같게 |

### 4. WireGuard 확인, docker 기동 순서

WireGuard 서버는 1차 테스트 때 호스트에 직접 설치한 것(`wg-quick@wg0`, `/etc/wireguard/wg0.conf`, 10.8.0.1)을 그대로 씁니다. compose에는 넣지 않습니다(같은 wg0를 두 번 만들면 충돌).

```bash
systemctl is-enabled wg-quick@wg0     # enabled
ip -4 addr show wg0                   # inet 10.8.0.1/24
wg show                               # peer 목록
```

mosquitto가 `10.8.0.1`에 바인딩하므로 부팅 때 docker가 wg0보다 늦게 떠야 합니다. 1차 가이드 4-7을 했다면 이미 있습니다(`cat`으로 확인).

```bash
cat /etc/systemd/system/docker.service.d/after-wg.conf 2>/dev/null || {
  mkdir -p /etc/systemd/system/docker.service.d
  printf '[Unit]\nAfter=wg-quick@wg0.service\nWants=wg-quick@wg0.service\n' > /etc/systemd/system/docker.service.d/after-wg.conf
  systemctl daemon-reload
}
```

1차 테스트 때 `10.8.0.2`로 넣은 개인 PC peer는 `10.8.0.3`으로 옮기고, `10.8.0.2`에는 팀 GPU 서버를 등록합니다(송출 MediaMTX가 `rtsp://10.8.0.2:8554/camN`을 끌어오기 때문). EC2에서 `wg0.conf`를 백업한 뒤 개인 PC peer의 `AllowedIPs`를 `10.8.0.3/32`로 바꾸고, GPU 서버 `[Peer]`(공개 키, `AllowedIPs = 10.8.0.2/32`)를 추가해 `wg syncconf wg0 <(wg-quick strip wg0)`로 적용합니다. 개인 PC WireGuard 앱의 Address도 `10.8.0.3/24`로 바꿉니다.

### 5. MQTT 계정 · 권한

```bash
bash scripts/setup-mosquitto.sh
```

### 6. 웹 파일 (웹을 함께 올릴 때)

PC에서 `cd web && npm ci && npm run build` 후 `web/dist/` 안의 파일을 서버의 `infra/app-server/web-dist/`로 옮깁니다. 없으면 `/`는 404이고 `/api/`·`/webrtc/`는 동작합니다.

### 7. 기동

```bash
docker compose pull
docker compose up -d mosquitto
docker compose run --rm backend alembic upgrade head      # DB 마이그레이션 (기동 때 자동으로 하지 않음)
docker compose run --rm backend python -m app.db.seed     # cam1~cam4 등록 (여러 번 실행해도 같음)
docker compose up -d
docker compose ps                                         # backend (healthy), 나머지 Up
```

웹 화면은 보안 그룹 app-sg의 TCP 80(`106.240.75.208/28`, 실습실 대역, 12/16)으로 엽니다. 위 포트 표 참고.

마이그레이션 전에 backend를 띄우면 MQTT 구독 작업이 바로 끝나는데 healthcheck는 healthy로 보입니다. 그때는 마이그레이션 후 `docker compose restart backend`.

## 확인

```bash
curl -s http://127.0.0.1/api/v1/health                    # {"status":"ok"}
docker compose logs backend | grep "MQTT 구독 시작"         # mosquitto:8883 client_id=backend-1
docker compose logs mosquitto | grep backend-1             # negotiated TLS..., u'backend'
wg show                                                    # 팀 GPU 서버 접속 후 latest handshake 가 보이면 터널 OK
```

MQTT 발행 시험 (터널 안, 팀 GPU 서버에서. `ca.crt`와 엔진 계정 필요):

```bash
docker run --rm --network host -v $PWD/ca.crt:/ca.crt:ro eclipse-mosquitto:2.1.2-alpine \
  mosquitto_pub -h 10.8.0.1 -p 8883 --cafile /ca.crt -u engine-cam1 -P '<비밀번호>' \
  -t cctv/cam1/status -q 1 -r -m '{"schema_version":"1.0","camera_id":"cam1","state":"online"}'
```

점검표 B2(서비스 인증) 확인: 틀린 비밀번호와 익명 접속은 `not authorised`로 끊깁니다. 다른 카메라 토픽 발행(`engine-cam1` → `cctv/cam2/...`)은 MQTT 3.1.1이 발행 거부를 알려 주지 않아 명령은 성공처럼 끝나지만, backend로 전달되지 않습니다(`mosquitto_sub -u backend -t 'cctv/+/events'`로 확인).

## HTTPS 인증서 (Let's Encrypt IP 인증서)

도메인 없이 Elastic IP로 받는 인증서라 `shortlived` 프로필(유효 6일)만 됩니다. certbot 5.3 이상(`--ip-address`)이 필요해 호스트에 설치하지 않고 `certbot/certbot` 이미지로 돌립니다.
nginx는 80에서 확인 파일(`/.well-known/acme-challenge/`)만 주고 나머지는 https로 넘깁니다.

처음 한 번 (nginx를 멈추고 standalone으로 발급):
```bash
docker compose stop nginx
docker run --rm -p 80:80 -v /etc/letsencrypt:/etc/letsencrypt -v /var/lib/letsencrypt:/var/lib/letsencrypt \
  certbot/certbot:v5.12.1 certonly --standalone --preferred-profile shortlived \
  --ip-address <Elastic IP> --agree-tos --register-unsafely-without-email --non-interactive
docker compose up -d nginx
bash scripts/renew-cert.sh      # 이후 갱신을 webroot 방식으로 바꿔 저장 (남은 기간이 길면 받지 않고 끝남)
```

자동 갱신: `scripts/renew-cert.sh`를 부팅 5분 뒤와 12시간마다 실행합니다. certbot은 남은 기간이 절반(3일) 아래일 때만 새로 받으므로 발급 한도에 걸리지 않고,
EC2가 며칠 꺼져 있어 인증서가 만료돼도 켜진 뒤 바로 다시 받습니다.
```bash
sudo tee /etc/systemd/system/team02-renew-cert.service > /dev/null <<'UNIT'
[Unit]
Description=team02 Let's Encrypt IP 인증서 갱신
After=docker.service network-online.target
Wants=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/bin/bash /root/final_project/infra/app-server/scripts/renew-cert.sh
UNIT
sudo tee /etc/systemd/system/team02-renew-cert.timer > /dev/null <<'UNIT'
[Unit]
Description=team02 인증서 갱신 (부팅 5분 뒤, 12시간마다)
[Timer]
OnBootSec=5min
OnUnitActiveSec=12h
[Install]
WantedBy=timers.target
UNIT
sudo systemctl daemon-reload && sudo systemctl enable --now team02-renew-cert.timer
systemctl list-timers team02-renew-cert.timer
```
확인: `docker run --rm -v /etc/letsencrypt:/etc/letsencrypt certbot/certbot:v5.12.1 certificates` (Expiry Date), 브라우저에서 `https://<Elastic IP>` 자물쇠.
첫 실제 갱신(발급 3일 뒤) 다음에 한 번 더 `certificates`로 만료일을 보고, 12시간마다 새로 받지 않는지 확인합니다(짧은 인증서를 매번 갱신하면 발급 한도에 걸림).

- certbot 이미지는 버전을 고정합니다(`scripts/renew-cert.sh`와 같은 `v5.12.1`). IP 인증서는 5.3 이상, webroot 갱신은 5.4 이상이 필요합니다.
- Elastic IP가 바뀌면 `.env`의 `PUBLIC_IP` · `WEBRTC_BASE_URL`과 함께 `nginx/default.conf`의 인증서 경로(`/etc/letsencrypt/live/<IP>/`)도 고치고, 새 IP로 첫 발급을 다시 합니다.
- HTTPS 배포본이므로 backend 세션 쿠키를 `SESSION_COOKIE_SECURE=true`로 켭니다(서버 `.env`, compose 전달은 #293에서 추가됨).

## 매일 아침 (EC2 18:00 자동 중지 후)

모든 서비스가 `restart: unless-stopped`라 EC2가 켜지면 자동으로 올라옵니다. RDS 기동에 몇 분 걸리는 동안 backend는 DB 연결을 3초마다 재시도합니다.

Elastic IP라 공인 IP는 바뀌지 않습니다. `.env`와 WireGuard 클라이언트의 Endpoint는 처음 한 번만 맞추면 됩니다.

## 업데이트

```bash
git pull
docker compose pull && docker compose up -d
bash scripts/setup-mosquitto.sh && docker compose restart mosquitto   # acl · 스크립트 · 인증서가 바뀌었을 때만
docker compose restart nginx                                          # nginx/default.conf 가 바뀌었을 때만 (파일 마운트라 up -d 로는 반영 안 됨)
```

## 아직 남은 것

- WHEP 로그인 연동(`authMethod: http`, 6장 #19, 12/28 전), 팀 GPU 서버 MediaMTX 읽기 계정이 생기면 `.env`의 `CAM1_SOURCE` · `CAM2_SOURCE`
- 실제 카메라 cam3 · cam4: B-frame이 있으면 WebRTC로 재생되지 않음. 연결 때 `has_b_frames` 확인(팀 GPU 서버 README 3장, 기존 테스트 카메라 IPC-DM5A1-W는 B-frame 있음). cam1 · cam2(가상 카메라)는 B-frame 없음
